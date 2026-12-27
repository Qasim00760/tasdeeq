import csv
import io
import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile

from .db import User, audit, cfg, engine, rows, sql, user
from .extract import norm
from .finance import iban_valid
from .invoices import lock
from .rules import key, money, similarity

router = APIRouter()
Kind = Literal["suppliers", "orders", "receipts"]
HEADERS = {
    "suppliers": "name,country,tax_number,iban",
    "orders": "number,supplier,currency,sku,description,quantity,price",
    "receipts": "reference,po,sku,received_on,quantity",
}


def orders(c, o):
    return rows(
        c,
        """SELECT p.*,l.description,l.quantity::text,l.price::text,l.sku,
    coalesce((SELECT sum(r.quantity) FROM receipts r WHERE r.organization_id=p.organization_id
    AND r.po=p.number AND r.sku=l.sku),0)::text AS received,
    coalesce((SELECT sum(x.quantity) FROM invoice_lines x JOIN invoices i ON i.id=x.invoice_id AND i.organization_id=x.organization_id
    WHERE x.organization_id=p.organization_id AND x.po=p.number AND x.po_sku=l.sku AND i.status IN ('approved','exported')),0)::text AS used
    FROM purchase_orders p JOIN purchase_order_lines l USING(organization_id,number)
    WHERE p.organization_id=:o ORDER BY p.number,l.sku""",
        o=o,
    )


@router.get("/catalog/{kind}")
def catalog(kind: Kind, page: int = Query(1, ge=1), u: User = Depends(user)):
    with engine.begin() as c:
        if kind == "suppliers":
            return rows(
                c,
                "SELECT * FROM suppliers WHERE organization_id=:o ORDER BY name LIMIT 30 OFFSET :start",
                o=u.org,
                start=(page - 1) * 30,
            )
        if kind == "receipts":
            return rows(
                c,
                "SELECT reference AS name,po,sku,received_on,quantity::text FROM receipts WHERE organization_id=:o ORDER BY received_on DESC,reference,po,sku LIMIT 30 OFFSET :start",
                o=u.org,
                start=(page - 1) * 30,
            )
        grouped: dict = {}
        for line in orders(c, u.org):
            grouped.setdefault(
                line["number"],
                dict(
                    number=line["number"],
                    supplier=line["supplier"],
                    currency=line["currency"],
                    lines=[],
                ),
            )["lines"].append(line)
        return list(grouped.values())[(page - 1) * 30 : page * 30]


@router.post("/catalog/{kind}")
def import_csv(kind: Kind, file: UploadFile, u: User = Depends(user)):
    u.require("admin")
    data = file.file.read(1_000_001)
    if len(data) > 1000000:
        raise HTTPException(413, "CSV exceeds 1 MB.")
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), strict=True)
        if reader.fieldnames != HEADERS[kind].split(","):
            raise HTTPException(422, "Use the template columns in order.")
        records = list(reader)
    except (csv.Error, UnicodeError) as e:
        raise HTTPException(422, "Invalid UTF-8 CSV.") from e
    if not 1 <= len(records) <= 1000:
        raise HTTPException(422, "Include 1 to 1,000 rows.")
    with engine.begin() as c:
        lock(c, u.org)
        names = {
            r["name"]
            for r in rows(
                c, "SELECT name FROM suppliers WHERE organization_id=:o", o=u.org
            )
        }
        pool = orders(c, u.org)
        existing = {x["number"] for x in pool}
        targets = {(x["number"], x["sku"]): x for x in pool}
        receipts = {
            (r["reference"], r["po"], r["sku"])
            for r in rows(
                c,
                "SELECT reference,po,sku FROM receipts WHERE organization_id=:o",
                o=u.org,
            )
        }
        known_tax_ids = {
            norm("tax_number", r["tax_number"])
            for r in rows(
                c, "SELECT tax_number FROM suppliers WHERE organization_id=:o", o=u.org
            )
            if r["tax_number"]
        }
        errors = []
        seen: set = set()
        headers: dict = {}
        for n, r in enumerate(records, 2):
            try:
                if None in r or any(v is None or len(v) > 250 for v in r.values()):
                    raise ValueError("Invalid column count or length")
                r = {k: v.strip() for k, v in r.items()}
                if kind == "suppliers":
                    if not r["name"] or r["country"] not in ["SA", "AE", "PK"]:
                        raise ValueError("Enter name and SA, AE or PK")
                    if key(r["name"]) in {key(s) for s in names}:
                        raise ValueError("Duplicate supplier")
                    if cfg.financial_mode(demo=u.demo):
                        tax_id = norm("tax_number", r["tax_number"])
                        if (
                            not tax_id
                            or not re.fullmatch(r"[0-9]{8,20}", tax_id)
                            or tax_id in known_tax_ids
                        ):
                            raise ValueError("Use a unique verified supplier tax ID")
                        if r["iban"] and not iban_valid(r["iban"]):
                            raise ValueError(
                                "Enter a valid verified supplier IBAN or leave it blank"
                            )
                        known_tax_ids.add(tax_id)
                        r["tax_number"] = tax_id
                    names.add(r["name"])
                    sql(
                        c,
                        "INSERT INTO suppliers VALUES(:o,:name,:country,:tax_number,:iban)",
                        o=u.org,
                        **r,
                    )
                elif kind == "receipts":
                    if not all(r.values()):
                        raise ValueError("Fill all receipt columns")
                    receipt_key = (r["reference"], r["po"], r["sku"])
                    if receipt_key in receipts:
                        raise ValueError(
                            "Receipt reference already imported for this PO and SKU"
                        )
                    target = targets.get((r["po"], r["sku"]))
                    r["quantity"] = norm("quantity", r["quantity"])
                    parsed = date.fromisoformat(r["received_on"])
                    if (
                        not target
                        or parsed > date.today()
                        or not r["quantity"]
                        or money(r["quantity"]) <= 0
                    ):
                        raise ValueError(
                            "Use an existing PO/SKU, received date and positive quantity"
                        )
                    remaining = money(target["quantity"]) - money(target["received"])
                    if money(r["quantity"]) > remaining:
                        raise ValueError(
                            "Receipt quantity exceeds the unreceived PO quantity"
                        )
                    target["received"] = str(
                        money(target["received"]) + money(r["quantity"])
                    )
                    receipts.add(receipt_key)
                    sql(
                        c,
                        "INSERT INTO receipts VALUES(:o,:reference,:po,:sku,:received_on,:quantity)",
                        o=u.org,
                        **r,
                    )
                else:
                    if not all(r.values()) or not re.fullmatch(
                        "[A-Z]{3}", r["currency"]
                    ):
                        raise ValueError("Fill all columns and use a currency code")
                    if r["supplier"] not in names:
                        raise ValueError("Unknown supplier")
                    k = r["number"]
                    if k in existing or (k, r["sku"]) in seen:
                        raise ValueError("Existing PO or duplicate SKU")
                    if headers.setdefault(k, (r["supplier"], r["currency"])) != (
                        r["supplier"],
                        r["currency"],
                    ):
                        raise ValueError("Inconsistent supplier or currency")
                    for a in ["quantity", "price"]:
                        r[a] = norm("unit_price", r[a])
                        if not r[a] or money(r[a]) <= 0:
                            raise ValueError("Use positive quantity and price")
                    seen.add((k, r["sku"]))
                    sql(
                        c,
                        "INSERT INTO purchase_orders VALUES(:o,:number,:supplier,:currency) ON CONFLICT DO NOTHING",
                        o=u.org,
                        **r,
                    )
                    sql(
                        c,
                        "INSERT INTO purchase_order_lines VALUES(:o,:number,:sku,:description,:quantity,:price)",
                        o=u.org,
                        **r,
                    )
            except ValueError as e:
                errors.append(f"Row {n} — {e}")
        if errors:
            raise HTTPException(422, "\n".join(errors))
        audit(c, u, "Imported " + kind, new=records)
        return {"count": len(records)}


def match(c, o, f, lines, opts, issues, *, financial=False):
    pool = orders(c, o)
    po = f.get("po_number")
    comparison = []

    def block(code, message, **facts):
        issues.append(dict(code=code, message=message, severity="block", facts=facts))

    if not po:
        candidates = [
            p
            for p in pool
            if key(p["supplier"]) == key(f.get("supplier"))
            and p["currency"] == f.get("currency")
        ]

        def score(p):
            items = max(
                (
                    1
                    if x.get("sku") == p["sku"]
                    else similarity(x.get("description"), p["description"])
                    for x in lines
                ),
                default=0,
            )
            return items + int(
                abs(money(f.get("subtotal")) - money(p["price"]) * money(p["quantity"]))
                <= money(opts["price"])
            )

        suggestions = list(
            dict.fromkeys(
                p["number"]
                for p in sorted(candidates, key=score, reverse=True)
                if score(p) > 0.55
            )
        )[:3]
        return {"suggestions": suggestions, "comparison": []}, {}
    targets = [p for p in pool if p["number"] == po]
    links: dict = {}
    if not targets:
        block("po_missing", "Purchase order not found.", number=po)
    elif key(targets[0]["supplier"]) != key(f.get("supplier")) or targets[0][
        "currency"
    ] != f.get("currency"):
        block(
            "po_header",
            "PO supplier or currency differs.",
            number=po,
            supplier=targets[0]["supplier"],
            currency=targets[0]["currency"],
        )
    else:
        if not lines:
            block("po_lines", "Add invoice lines for two-way matching.", number=po)
        for n, x in enumerate(lines):
            target = next((p for p in targets if p["sku"] == x.get("sku")), None)
            if not target and not financial:
                candidates = [
                    p
                    for p in targets
                    if similarity(p["description"], x.get("description")) >= 0.7
                ]
                if len(candidates) == 1:
                    target = candidates[0]
            if (
                not target
                or not x.get("quantity")
                or not x.get("unit_price")
                or money(x.get("quantity")) <= 0
            ):
                block(
                    "po_line",
                    f"Line {n + 1} needs a unique match, positive quantity and unit price.",
                    number=po,
                    line=n + 1,
                )
                continue
            links[n] = target["sku"]
            price_tol = (
                min(money(opts["price"]), money("0.01"))
                if financial
                else money(opts["price"])
            )
            if abs(money(target["price"]) - money(x["unit_price"])) > price_tol:
                block(
                    "po_price",
                    f"Line {n + 1} price differs from PO price {target['price']}.",
                    ordered=target["price"],
                    printed=x["unit_price"],
                )
        for t in targets:
            qty = sum(
                (
                    money(lines[n]["quantity"])
                    for n, sku in links.items()
                    if sku == t["sku"]
                ),
                money(0),
            )
            remaining = money(t["quantity"]) - money(t["used"]) - qty
            facts = dict(
                sku=t["sku"],
                ordered=t["quantity"],
                already=t["used"],
                current=str(qty),
                difference=str(remaining),
            )
            if financial:
                received = money(t["received"])
                outstanding = received - money(t["used"]) - qty
                facts.update(
                    received=t["received"], received_difference=str(outstanding)
                )
                if qty and outstanding < 0:
                    block(
                        "receipt_shortage",
                        f"{t['sku']} exceeds received, uninvoiced quantity by {-outstanding}.",
                        **facts,
                    )
            comparison.append(facts)
            if remaining < -(money(0) if financial else money(opts["quantity"])):
                block(
                    "overbilling",
                    f"{t['sku']} exceeds remaining PO quantity by {-remaining}.",
                    **facts,
                )
    return {"comparison": comparison, "suggestions": []}, links
