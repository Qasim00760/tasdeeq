import csv
import hmac
import io
import ipaddress
import socket
import time
from datetime import date
from decimal import Decimal, localcontext
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

import urllib3
import xlsxwriter
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from .bank import current_bank_ok
from .db import User, audit, cfg, digest, engine, js, row, sql, user
from .extract import HEAD, LINE, NUM
from .finance import structured_profile_ok
from .invoices import detail, lock, verified_source
from .workflow import settings

router = APIRouter()


def endpoint(url):
    try:
        p = urlsplit(url)
        if (
            p.scheme != "https"
            or not p.hostname
            or p.username
            or p.password
            or p.port not in (None, 443)
            or p.fragment
            or any(ch.isspace() for ch in url)
        ):
            raise ValueError
        addresses = [
            ipaddress.ip_address(x[4][0])
            for x in socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
        ]
        if not addresses or any(
            not a.is_global
            or a.is_multicast
            or a.is_reserved
            or (a.version == 6 and (a.ipv4_mapped or a.sixtofour or a.teredo))
            for a in addresses
        ):
            raise ValueError
        return p, str(addresses[0])
    except (OSError, ValueError) as exc:
        raise HTTPException(422, "Use a public HTTPS webhook on port 443.") from exc


def safe(s):
    if not isinstance(s, str):
        return s
    return (
        "'" + s
        if s.lstrip(" \t\r\n\ufeff").startswith(("=", "-", "+", "@"))
        or s.startswith(("\t", "\r", "\n"))
        else s
    )


BATCH_AMOUNTS = ("subtotal", "tax_amount", "total", "amount_due")


def batch_reference(org, key):
    # Include the organization boundary; the stored key already includes sorted
    # unique IDs and the format. No invoice number or supplier data in filenames.
    return digest(js(["xlsx-batch-v1", str(org), key]).encode())[:24]


def batch_summary(book, docs, reference, heading):
    sheet = book.add_worksheet("Batch summary")
    sheet.set_column(0, 0, 39)
    sheet.set_column(1, 6, 26)
    sheet.freeze_panes(7, 1)
    sheet.merge_range(
        0, 0, 0, 6, "Approved invoice data — not an accounting posting", heading
    )
    sheet.write_row(1, 0, ["Batch reference", reference])
    sheet.write_row(2, 0, ["Invoice count", len(docs)])
    sheet.write_row(3, 0, ["Line count", sum(len(d["lines"]) for d in docs)])
    sheet.merge_range(
        4,
        0,
        4,
        6,
        "Actual file totals by currency (exact decimal text; no conversion).",
    )
    sheet.merge_range(
        5,
        0,
        5,
        6,
        "Reconcile against your own selection/import report; batches may overlap.",
    )
    sheet.write_row(
        6, 0, ["Currency", "Invoice count", "Line count", *BATCH_AMOUNTS], heading
    )
    groups: dict[str, list] = {}
    for doc in docs:
        currency = doc["fields"].get("currency")
        group = currency if currency in {"SAR", "AED", "PKR"} else "UNSPECIFIED"
        groups.setdefault(group, []).append(doc)
    for n, (currency, group) in enumerate(sorted(groups.items()), 7):
        sheet.write_row(
            n, 0, [currency, len(group), sum(len(d["lines"]) for d in group)]
        )
        for j, field in enumerate(BATCH_AMOUNTS, 3):
            values = [d["fields"].get(field) for d in group]
            missing = sum(v is None or v == "" for v in values)
            if currency == "UNSPECIFIED":
                label = "INCOMPLETE (currency)"
            elif missing:
                label = f"INCOMPLETE ({missing} missing)"
            else:
                # Fields are bounded normalized decimals (18 digits + 8 places),
                # at most 100 documents. Avoid implicit Decimal context rounding.
                with localcontext() as context:
                    context.prec = 40
                    total = sum((Decimal(v) for v in values), Decimal(0))
                label = format(total, "f")
                integer, _, fraction = label.partition(".")
                label = integer + "." + fraction.ljust(2, "0")
            sheet.write_string(n, j, label)


def encode(docs, fmt, *, reference=None):
    if fmt in ("json", "webhook"):
        return js(docs).encode()
    if fmt == "csv":
        buf = io.StringIO(newline="")
        writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
        writer.writerow(["id", *HEAD])
        for x in docs:
            writer.writerow(
                [
                    x["id"],
                    *[
                        Decimal(x["fields"][k])
                        if k in NUM and x["fields"].get(k)
                        else safe(x["fields"].get(k))
                        for k in HEAD
                    ],
                ]
            )
        return buf.getvalue().encode("utf-8-sig")
    file = io.BytesIO()
    with xlsxwriter.Workbook(
        file,
        {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False},
    ) as book:
        datefmt = book.add_format({"num_format": "yyyy-mm-dd"})
        moneyfmt = book.add_format({"num_format": "#,##0.00######"})
        heading = book.add_format(
            {"bg_color": "#174E51", "font_color": "white", "bold": True}
        )
        if reference is not None:
            batch_summary(book, docs, reference, heading)
        for name, keys, section in [
            ("Invoices", HEAD, "fields"),
            ("Line items", LINE, "lines"),
            ("Check results", ["code", "severity", "message", "facts"], "checks"),
        ]:
            sheet = book.add_worksheet(name)
            sheet.freeze_panes(1, 1)
            sheet.set_column(0, len(keys), 21)
            sheet.write_row(0, 0, ["id", *keys], heading)
            n = 0
            for inv in docs:
                for item in [inv[section]] if section == "fields" else inv[section]:
                    n += 1
                    sheet.write_string(n, 0, str(inv["id"]))
                    for j, k in enumerate(keys, 1):
                        v = item.get(k)
                        if v is None:
                            continue
                        if k in NUM:
                            value = Decimal(v)
                            # XLSX numbers use binary floating point and Excel
                            # preserves only 15 significant digits. Use a text
                            # cell when necessary instead of silently rounding.
                            if len(value.normalize().as_tuple().digits) > 15:
                                sheet.write_string(n, j, format(value, "f"))
                            else:
                                sheet.write_number(n, j, value, moneyfmt)
                        elif k in ("issue_date", "due_date"):
                            sheet.write_datetime(n, j, date.fromisoformat(v), datefmt)
                        else:
                            sheet.write_string(
                                n, j, safe(js(v) if isinstance(v, dict) else str(v))
                            )
            sheet.autofilter(0, 0, n, len(keys))
    return file.getvalue()


class Batch(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=100)
    format: Literal["csv", "xlsx", "json", "webhook"]


@router.post("/exports")
def export(body: Batch, u: User = Depends(user)):
    u.require("clerk", "approver", "admin")
    ids = sorted(set(body.ids))
    fmt = body.format
    financial = cfg.financial_mode(demo=u.demo)
    if fmt == "webhook" and financial:
        raise HTTPException(
            403,
            "Financial pilot supports reviewed file downloads only; webhook delivery is disabled.",
        )
    key = digest(js([fmt, ids]).encode())
    reference = batch_reference(u.org, key) if financial and fmt == "xlsx" else None
    with engine.begin() as c:
        lock(c, u.org)
        if financial:
            for i in ids:
                inv = detail(c, u, i)
                if inv["status"] not in ("approved", "exported") or not inv[
                    "detail"
                ].get("finance_approved"):
                    raise HTTPException(
                        409,
                        "Invoice needs financial-mode verification and independent approval before export.",
                    )
                verified_source(u, i, inv)
                embedded = inv["detail"].get("embedded_ubl")
                if embedded:
                    supplier = row(
                        c,
                        "SELECT country FROM suppliers WHERE organization_id=:o AND name=:n",
                        o=u.org,
                        n=inv["fields"].get("supplier"),
                    )
                    if not structured_profile_ok(embedded, supplier):
                        raise HTTPException(
                            409,
                            "Structured invoice type or profile needs verified reprocessing before export.",
                        )
                if not current_bank_ok(c, u.org, inv["fields"]):
                    raise HTTPException(
                        409,
                        "Supplier master or bank verification changed; re-review the invoice before export.",
                    )
        previous = row(
            c,
            "SELECT data FROM exports WHERE organization_id=:o AND key=:k",
            o=u.org,
            k=key,
        )
        if previous:
            data = bytes(previous["data"])
        else:
            docs = []
            for i in ids:
                inv = detail(c, u, i)
                if inv["status"] not in ("approved", "exported"):
                    raise HTTPException(409, "Select only approved invoices.")
                docs.append({k: inv[k] for k in ["id", "fields", "lines", "checks"]})
                sql(
                    c,
                    "UPDATE invoices SET status='exported',version=version+1 WHERE organization_id=:o AND id=:i",
                    o=u.org,
                    i=i,
                )
                audit(
                    c,
                    u,
                    "Exported",
                    i,
                    inv["status"],
                    "exported",
                    f"{fmt} batch {reference}" if reference else fmt,
                )
            data = encode(docs, fmt, reference=reference)
            sql(
                c,
                "INSERT INTO exports VALUES(:o,:k,:f,cast(:ids as jsonb),:data)",
                o=u.org,
                k=key,
                f=fmt,
                ids=js(ids),
                data=data,
            )
            if fmt == "webhook":
                url = settings(c, u.org)["webhook"]
                if u.demo or not url or not cfg.webhook_secret:
                    raise HTTPException(
                        422,
                        "Administrator must configure webhook URL and signing secret.",
                    )
                endpoint(url)
                sql(
                    c,
                    "INSERT INTO jobs(organization_id,invoice_id,kind,phase) VALUES(:o,:i,:k,:url)",
                    o=u.org,
                    i=ids[0],
                    k="webhook:" + key,
                    url=url,
                )
        if fmt == "webhook":
            return {
                "id": key,
                "status": "Previously queued" if previous else "Queued for delivery",
            }
        filename = f"invoices-{reference}.xlsx" if reference else f"invoices.{fmt}"
        return Response(
            data,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )


def send(url, key, data):
    parsed, ip = endpoint(url)
    if not cfg.webhook_secret:
        raise ValueError("Missing secret")
    stamp = str(int(time.time()))
    signature = hmac.digest(
        cfg.webhook_secret.encode(), stamp.encode() + b"." + data, "sha256"
    ).hex()
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    with urllib3.HTTPSConnectionPool(
        ip,
        443,
        assert_hostname=parsed.hostname,
        server_hostname=parsed.hostname,
        cert_reqs="CERT_REQUIRED",
    ) as pool:
        r = pool.urlopen(
            "POST",
            path,
            body=data,
            headers={
                "Host": parsed.hostname,
                "Content-Type": "application/json",
                "X-Signature": signature,
                "X-Timestamp": stamp,
                "Idempotency-Key": key,
            },
            redirect=False,
            retries=False,
            timeout=10,
            preload_content=False,
        )
        r.close()
        return r.status


def deliver(j):
    org = j["organization_id"]
    key = j["kind"].split(":")[1]
    with engine.begin() as c:
        batch = row(
            c,
            "SELECT data,ids FROM exports WHERE organization_id=:o AND key=:k",
            o=org,
            k=key,
        )
        if cfg.financial_mode(demo=False):
            # Old queued exports must not start sending private financial
            # documents after an operator enables the controlled pilot.
            if batch and row(
                c, "SELECT lease FROM jobs WHERE lease=:l FOR UPDATE", l=j["lease"]
            ):
                for i in batch["ids"]:
                    audit(
                        c,
                        User(str(org), "system", "Worker", "system"),
                        "Webhook blocked by financial policy",
                        i,
                    )
                sql(c, "DELETE FROM jobs WHERE lease=:l", l=j["lease"])
            return
    try:
        status = send(j["phase"], key, bytes(batch["data"]))
    except Exception:
        status = 0
    ok = 200 <= status < 300
    with engine.begin() as c:
        if not row(c, "SELECT lease FROM jobs WHERE lease=:l FOR UPDATE", l=j["lease"]):
            return
        for i in batch["ids"]:
            audit(
                c,
                User(str(org), "system", "Worker", "system"),
                "Webhook delivered" if ok else "Webhook failed",
                i,
                new={"export": key, "attempt": j["attempts"], "status": status},
            )
        if ok or j["attempts"] >= 4:
            sql(c, "DELETE FROM jobs WHERE lease=:l", l=j["lease"])
        else:
            sql(
                c,
                "UPDATE jobs SET lease=null,available=now()+:s*interval '1 second' WHERE lease=:l",
                s=2 ** j["attempts"],
                l=j["lease"],
            )
