import { useState, useEffect, useRef } from "react";
import {
  ChevronLeft,
  ChevronRight,
  RotateCw,
  ZoomIn,
  ZoomOut,
  ArrowLeft,
  Download,
  Plus,
  Trash2,
} from "lucide-react";
import { api } from "./api";
import type { Invoice, User, Fields } from "./types";
export const title = (k: string) =>
  k
    .replaceAll("_", " ")
    .replace(/^./, (s) => s.toUpperCase())
    .replace(/^Po /, "PO ")
    .replace("Iban", "IBAN")
    .replace("Sku", "SKU");
export const statusName = (s: string) =>
  s === "ready_for_approval" ? "Ready for approval" : title(s);
export function Status({ s }: { s: string }) {
  return <span className={"badge " + s}>{statusName(s)}</span>;
}
export function download(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
const groups = {
  Document:
    "invoice_number issue_date due_date currency po_number type issue_time language original_invoice",
  Amounts:
    "subtotal discount tax_rate tax_amount shipping total amount_due tax_mode",
  Supplier: "supplier supplier_ar tax_number address iban",
  Buyer: "buyer buyer_tax_number",
};
const cols =
  "description sku quantity unit unit_price discount tax_rate line_total".split(
    " ",
  );
export default function Review({
  id,
  user,
  financial = false,
  back,
  changed,
  prev,
  next,
}: {
  id: string;
  user: User;
  financial?: boolean;
  back: () => void;
  changed: () => void;
  prev?: () => void;
  next?: () => void;
}) {
  const [x, set] = useState<Invoice>(),
    [err, fail] = useState(""),
    [field, select] = useState("invoice_number"),
    [tab, show] = useState("Fields");
  const [page, go] = useState(1),
    [preview, setPreview] = useState<{ key: string; url?: string; error?: string }>(),
    [previewAttempt, retryPreview] = useState(0),
    [zoom, scale] = useState(100),
    [angle, rotate] = useState(0);
  const [financeReview, reviewFinance] = useState(false);
  const [confirmed, confirm] = useState<string[]>([]),
    [busy, wait] = useState(false),
    [reason, note] = useState(""),
    [message, info] = useState("");
  const path = "/invoices/" + id;
  const previewKey = path + ":" + page + ":" + previewAttempt;
  const viewer = useRef<HTMLDivElement>(null);
  const currentPreview = preview?.key === previewKey ? preview : undefined;
  const editable =
    user.role !== "approver" &&
    x &&
    ["needs_review", "ready_for_approval", "approved", "rejected"].includes(
      x.status,
    );
  async function act(action: string, body?: object, method?: string) {
    fail("");
    info("");
    wait(true);
    try {
      const data = await api(path + action, body, method);
      set(data);
      confirm([]);
      reviewFinance(false);
      note("");
      if (body) {
        info("Saved · " + statusName(data.status));
        changed();
      }
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    act("");
  }, [path]);
  useEffect(() => {
    if (!x || !["processing", "queued"].includes(x.status)) return;
    const timer = setTimeout(() => act(""), 900);
    return () => clearTimeout(timer);
  }, [x]);
  useEffect(() => {
    let live = true,
      object = "";
    const controller = new AbortController();
    // A ticket or image request that stalls must become retryable as well.
    const timer = window.setTimeout(() => controller.abort(), 45000);
    api(path + "/ticket?page=" + page, undefined, undefined, controller.signal)
      .then((t) =>
        live ? api(t.path, undefined, undefined, controller.signal) : undefined,
      )
      .then((b) => {
        if (!live) return;
        if (!(b instanceof Blob)) throw Error("Unexpected preview response.");
        object = URL.createObjectURL(b);
        setPreview({ key: previewKey, url: object });
      })
      .catch((e) => {
        if (live)
          setPreview({
            key: previewKey,
            error: controller.signal.aborted ? "Preview request timed out." : String(e),
          });
      })
      .finally(() => clearTimeout(timer));
    return () => {
      live = false;
      controller.abort();
      clearTimeout(timer);
      if (object) URL.revokeObjectURL(object);
    };
  }, [path, page, previewKey]);
  const save = () =>
    x &&
    act(
      "",
      { version: x.version, fields: x.fields, lines: x.lines, confirmed, finance_review: financeReview },
      "PUT",
    );
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.ctrlKey && e.key === "Enter" && editable && !busy) {
        e.preventDefault();
        save();
      }
      if (e.altKey && e.key === "ArrowRight") next?.();
      if (e.altKey && e.key === "ArrowLeft") prev?.();
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  if (!x)
    return (
      <section>
        <button onClick={back}>Back</button>
        <p role="status">{err || "Loading invoice…"}</p>
      </section>
    );
  const ev = x.evidence[field],
    box = ev?.page === page ? ev.box : undefined;
  const update = (k: string, v: string) => {
    reviewFinance(false);
    set({ ...x, fields: { ...x.fields, [k]: v || null } });
  };
  const editLine = (n: number, k: string, v: string) => {
    reviewFinance(false);
    set({
      ...x,
      lines: x.lines.map((l, j) => (n === j ? { ...l, [k]: v || null } : l)),
    });
  };
  const actions = (
    <>
      <button
        className="icon"
        aria-label="Previous invoice"
        disabled={!prev}
        onClick={prev}
      >
        <ChevronLeft />
      </button>
      <button
        className="icon"
        aria-label="Next invoice"
        disabled={!next}
        onClick={next}
      >
        <ChevronRight />
      </button>
    </>
  );
  return (
    <section className="review">
      <div className="row between heading">
        <div className="row">
          <button className="icon" aria-label="Back to list" onClick={back}>
            <ArrowLeft />
          </button>
          <h1>{x.fields.invoice_number || x.name}</h1>
          <Status s={x.status} />
        </div>
        <div className="row">
          {actions}
          {editable && (
            <button className="primary" onClick={save} disabled={busy}>
              Save &amp; recheck
            </button>
          )}
        </div>
      </div>
      {err && (
        <div role="alert">
          {err} <button onClick={() => act("")}>Reload</button>
        </div>
      )}
      {message && <p role="status">{message}</p>}
      {financial && editable && (
        <label className="notice">
          <input type="checkbox" checked={financeReview} onChange={(e) => reviewFinance(e.target.checked)} />
          {" "}I checked the full original invoice, every saved header and line, and matched them to the supporting records. Save this review for the independent approver.
        </label>
      )}
      {financial && !editable && x.detail.finance_review && (
        <p className="notice">Clerk confirmed full review. Independently verify the original and matching records before approval.</p>
      )}
      {x.failure && (
        <div role="alert">
          {x.failure}{" "}
          {user.role !== "approver" && (
            <button onClick={() => act("/retry", {})}>Retry</button>
          )}
        </div>
      )}
      <div className="split">
        <div className="paper panel">
          <div className="row between tools">
            <div className="row">
              <button
                aria-label="Previous page"
                disabled={page <= 1}
                onClick={() => go(page - 1)}
              >
                <ChevronLeft />
              </button>
              {page} / {x.pages}
              <button
                aria-label="Next page"
                disabled={page >= x.pages}
                onClick={() => go(page + 1)}
              >
                <ChevronRight />
              </button>
            </div>
            <div className="row">
              <button
                aria-label="Zoom out"
                disabled={zoom <= 50}
                onClick={() => scale(zoom - 25)}
              >
                <ZoomOut />
              </button>
              {zoom}%
              <button
                aria-label="Zoom in"
                disabled={zoom >= 250}
                onClick={() => scale(zoom + 25)}
              >
                <ZoomIn />
              </button>
              <button aria-label="Rotate" onClick={() => rotate(angle + 90)}>
                <RotateCw />
              </button>
              <button
                aria-label="Download original"
                onClick={() =>
                  api(path + "/ticket")
                    .then((t) => api(t.path))
                    .then((b) => download(b, x.name))
                    .catch((e) => fail(String(e)))
                }
              >
                <Download />
              </button>
            </div>
          </div>
          <div
            className="viewer"
            ref={viewer}
            tabIndex={0}
            role="region"
            aria-label="Document viewer"
          >
            {currentPreview?.url ? (
              <div
                className="sheet"
                style={{
                  width: zoom + "%",
                  transform: "rotate(" + angle + "deg)",
                }}
              >
                <img
                  src={currentPreview.url}
                  alt={"Invoice page " + page}
                  onError={() =>
                    setPreview((state) =>
                      state?.key === previewKey
                        ? { key: previewKey, error: "Preview image could not be displayed." }
                        : state,
                    )
                  }
                />
                {box && (
                  <span
                    className="highlight"
                    style={{
                      left: 100 * box[0] + "%",
                      top: 100 * box[1] + "%",
                      width: 100 * box[2] + "%",
                      height: 100 * box[3] + "%",
                    }}
                  />
                )}
              </div>
            ) : currentPreview?.error ? (
              <div role="alert" className="preview-error">
                <strong>Source preview unavailable</strong>
                <p>{currentPreview.error}</p>
                <p>Retry or download the original before making a decision.</p>
                <button
                  onClick={() => {
                    viewer.current?.focus();
                    retryPreview((n) => n + 1);
                  }}
                >
                  Retry preview
                </button>
              </div>
            ) : (
              <span role="status">Loading document…</span>
            )}
          </div>
          <div className="source">
            <b>{title(field)}</b> ·{" "}
            {ev ? (
              <>
                Page {ev.page} · {ev.state} · <bdi>{ev.source}</bdi>
              </>
            ) : (
              "No source text"
            )}
          </div>
        </div>
        <div className="panel inspector">
          <div className="tabs">
            {["Fields", "Lines", "Checks", "PO", "History"].map((k) => (
              <button key={k} aria-pressed={tab === k} onClick={() => show(k)}>
                {k}
                {k === "Checks" ? " (" + x.checks.length + ")" : ""}
              </button>
            ))}
          </div>
          <div
            className="scroll"
            tabIndex={0}
            role="region"
            aria-label="Review panel"
          >
            {x.checks
              .filter(
                (c) =>
                  c.severity === "block" &&
                  (financial || !x.overrides[c.code]) &&
                  tab === "Fields",
              )
              .map((c, i) => (
                <div key={i} className="issue block">
                  {c.message}
                </div>
              ))}
            {tab === "Fields" &&
              Object.entries(groups).map(([name, keys]) => (
                <fieldset key={name}>
                  <legend>{name}</legend>
                  <div className="fields">
                    {keys.split(" ").map((k) => (
                      <label key={k}>
                        {title(k)}
                        <input
                          dir="auto"
                          aria-label={title(k)}
                          value={x.fields[k] ?? ""}
                          readOnly={!editable}
                          onFocus={() => {
                            select(k);
                            go(x.evidence[k]?.page || 1);
                          }}
                          onChange={(e) => update(k, e.target.value)}
                        />
                        <small>
                          {!x.fields[k]
                            ? "Missing"
                            : x.detail.corrected?.includes(k) &&
                                !x.checks.some((c) => c.code === "source_" + k)
                              ? "Reviewed manually"
                              : x.evidence[k]?.state === "Verified" &&
                                  x.fields[k] === x.evidence[k]?.value
                                ? "Verified"
                                : x.evidence[k]?.state ===
                                      "not independently checked" &&
                                    x.fields[k] === x.evidence[k]?.value
                                  ? "Not verified"
                                  : "Check this"}
                        </small>
                        {editable &&
                          (x.evidence[k]?.state === "Check this" ||
                            x.checks.some((c) => c.code === "source_" + k)) &&
                          !x.detail.corrected?.includes(k) && (
                            <span>
                              <input
                                type="checkbox"
                                checked={confirmed.includes(k)}
                                onChange={(e) =>
                                  confirm(
                                    e.target.checked
                                      ? [...confirmed, k]
                                      : confirmed.filter((v) => v !== k),
                                  )
                                }
                              />{" "}
                              Confirm source
                            </span>
                          )}
                      </label>
                    ))}
                  </div>
                </fieldset>
              ))}
            {tab === "Lines" && (
              <>
                {x.lines.map((l, i) => (
                  <fieldset key={i}>
                    <legend>Line {i + 1}</legend>
                    <div className="fields">
                      {cols.map((k) => (
                        <label key={k}>
                          {title(k)}
                          <input
                            dir="auto"
                            readOnly={!editable}
                            value={l[k] ?? ""}
                            onChange={(e) => editLine(i, k, e.target.value)}
                          />
                        </label>
                      ))}
                    </div>
                    {editable && (
                      <button
                        onClick={() => {
                          reviewFinance(false);
                          set({
                            ...x,
                            lines: x.lines.filter((_, n) => n !== i),
                          });
                        }}
                      >
                        <Trash2 /> Remove line
                      </button>
                    )}
                  </fieldset>
                ))}
                {editable && (
                  <button
                    onClick={() => {
                      reviewFinance(false);
                      set({ ...x, lines: [...x.lines, {} as Fields] });
                    }}
                  >
                    <Plus /> Add line
                  </button>
                )}
              </>
            )}
            {tab === "Checks" && (
              <>
                {x.detail.embedded_ubl && (
                  <details className="issue info">
                    <summary>Embedded UBL XML candidate · not signature or clearance validated</summary>
                    <p>Compare this source with the visible invoice. Disagreements hold financial-mode invoices.</p>
                    <pre>{JSON.stringify(x.detail.embedded_ubl, null, 2)}</pre>
                  </details>
                )}
                {!x.checks.length && <p>All checks passed.</p>}
                {x.checks.map((c, i) => (
                  <div className={"issue " + c.severity} key={i}>
                    <b>{title(c.severity)}</b> · {c.message}
                    {!financial && x.overrides[c.code] && (
                      <p>Overridden · {x.overrides[c.code]}</p>
                    )}
                    <details>
                      <summary>Compared values</summary>
                      <pre>{JSON.stringify(c.facts, null, 2)}</pre>
                    </details>
                    {!financial && user.role === "admin" &&
                      c.severity === "block" &&
                      !x.overrides[c.code] && (
                        <>
                          <label>
                            Reason
                            <input
                              value={reason}
                              onChange={(e) => note(e.target.value)}
                            />
                          </label>
                          <button
                            disabled={busy || !reason.trim()}
                            onClick={() =>
                              act("/override", {
                                code: c.code,
                                version: x.version,
                                reason,
                              })
                            }
                          >
                            Override block
                          </button>
                        </>
                      )}
                  </div>
                ))}
              </>
            )}
            {tab === "PO" && (
              <>
                <h2>{financial ? "Three-way matching" : "Two-way matching"}</h2>
                {x.detail.comparison?.length ? (
                  <div
                    className="tablewrap"
                    tabIndex={0}
                    role="region"
                    aria-label="PO comparison"
                  >
                    <table>
                      <thead>
                        <tr>
                          {[
                            "SKU",
                            "Ordered",
                            "Already invoiced",
                            "This invoice",
                            "Difference",
                            ...(financial ? ["Received", "Received balance"] : []),
                          ].map((h) => (
                            <th key={h}>{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {x.detail.comparison.map((r) => (
                          <tr key={r.sku}>
                            {[
                              "sku",
                              "ordered",
                              "already",
                              "current",
                              "difference",
                              ...(financial ? ["received", "received_difference"] : []),
                            ].map((k) => (
                              <td key={k}>{r[k]}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p>No matched lines.</p>
                )}
                {x.detail.suggestions?.map((po) => (
                  <p key={po}>
                    Suggested · {po}{" "}
                    {editable && (
                      <button
                        onClick={() => {
                          update("po_number", po);
                          show("Fields");
                        }}
                      >
                        Use PO
                      </button>
                    )}
                  </p>
                ))}
              </>
            )}
            {tab === "History" &&
              x.history.map((h, i) => (
                <details className="event" key={i}>
                  <summary>
                    {h.action} · {new Date(h.created).toLocaleString()}
                    <small>
                      {h.label}
                      {h.reason ? " · " + h.reason : ""}
                    </small>
                  </summary>
                  <pre>
                    {JSON.stringify(
                      { before: h.old_value, after: h.new_value },
                      null,
                      2,
                    )}
                  </pre>
                </details>
              ))}
          </div>
          <ReviewDecision
            user={user}
            invoice={x}
            busy={busy}
            reason={reason}
            note={note}
            decide={(approve) =>
              act("/decision", { version: x.version, comment: reason, approve })
            }
          />
        </div>
      </div>
      <small>
        Alt + ← / → to navigate invoices · Ctrl + Enter to save corrections
      </small>
    </section>
  );
}

type DecisionInvoice = Pick<Invoice, "status" | "uploader" | "approvals"> & {
  history: Pick<Invoice["history"][number], "actor" | "action">[];
};

export function ReviewDecision({
  user,
  invoice,
  busy,
  reason,
  note,
  decide,
}: {
  user: Pick<User, "actor" | "role">;
  invoice: DecisionInvoice;
  busy: boolean;
  reason: string;
  note: (value: string) => void;
  decide: (approve: boolean) => void;
}) {
  if (user.role !== "approver" || invoice.status !== "ready_for_approval")
    return null;
  if (invoice.approvals.some((a) => a.actor === user.actor))
    return <p role="status">Awaiting second approval from another approver</p>;
  const independent =
    invoice.uploader !== user.actor &&
    !invoice.history.some(
      (h) =>
        h.actor === user.actor && ["Edited", "Override"].includes(h.action),
    );
  const disabled = busy || !reason.trim();
  return (
    <div className="decision">
      <label>
        Decision comment
        <input value={reason} onChange={(e) => note(e.target.value)} />
      </label>
      <div className="row">
        <button
          className="primary"
          disabled={disabled || !independent}
          onClick={() => decide(true)}
        >
          Approve
        </button>
        <button disabled={disabled} onClick={() => decide(false)}>
          Reject
        </button>
        {!independent && <small>An independent approver is required.</small>}
        {invoice.approvals.length > 0 && (
          <small>Awaiting second approval</small>
        )}
      </div>
    </div>
  );
}
