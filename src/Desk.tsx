import Quality from "./Quality";
import BankChanges from "./BankChanges";
import { ChartNoAxesColumn } from "lucide-react";
import { useState, useEffect } from "react";
import {
  LayoutDashboard,
  Files,
  ClipboardCheck,
  ShieldCheck as ShieldCheckPlaceholder,
  Building2,
  ShoppingCart,
  Settings2,
  LogOut,
  Upload,
  Search,
  ArrowUpRight,
  Timer,
  Coins,
  Menu,
  ChevronRight,
  FileText,
  TriangleAlert,
  BadgeCheck,
  Inbox,
  PanelsTopLeft,
} from "lucide-react";
import { api, amount, brand } from "./api";
import type { Invoice, User } from "./types";
import Review, { Status, title, statusName, download } from "./Review";
import Catalog from "./Catalog";
import Settings from "./Settings";
export type Profile = { user: User; provider: string; financial_mode?: boolean };
const nav = {
  Overview: LayoutDashboard,
  Invoices: Files,
  Approvals: ClipboardCheck,
  Suppliers: Building2,
  "Purchase orders": ShoppingCart,
  "Goods receipts": ClipboardCheck,
  "Bank changes": ShieldCheckPlaceholder,
  Quality: ChartNoAxesColumn,
  Settings: Settings2,
};
const statuses = [
  "approved_this_month",
  "queued",
  "processing",
  "needs_review",
  "ready_for_approval",
  "approved",
  "rejected",
  "exported",
  "failed",
];
type Stats = {
  count: number;
  review: number;
  ready: number;
  approved: number;
  seconds: string;
  cost: string;
  totals: { currency: string; total: string }[];
  problems: { code: string; count: number }[];
  webhook: boolean;
};
export function Brand() {
  return (
    <div className="brand">
      <span>
        <PanelsTopLeft />
      </span>
      {brand}
    </div>
  );
}
export default function Desk({
  me,
  logout,
  switchRole,
}: {
  me: Profile;
  logout: () => void;
  switchRole?: () => void;
}) {
  const u = me.user;
  const [screen, go] = useState(
      u.role === "approver" ? "Approvals" : "Overview",
    ),
    [id, open] = useState(""),
    [mobile, expand] = useState(false);
  const [status, filter] = useState(""),
    [q, search] = useState(""),
    [sort, order] = useState("newest"),
    [page, step] = useState(1);
  const [list, set] = useState<Invoice[]>(),
    [stats, report] = useState<Stats>(),
    [error, fail] = useState(""),
    [message, say] = useState(""),
    [stamp, reload] = useState(0);
  const [selected, pick] = useState<string[]>([]),
    [format, choose] = useState("xlsx"),
    [busy, wait] = useState(false);
  const dashboard = screen === "Overview",
    queue = screen === "Approvals";
  const idx = list?.findIndex((x) => x.id === id) ?? -1;
  function navigate(name: string, s = "") {
    go(name);
    filter(s);
    search("");
    step(1);
    open("");
    expand(false);
    pick([]);
    say("");
    fail("");
    reload((v) => v + 1);
  }
  useEffect(() => {
    let live = true,
      timer: number;
    async function load() {
      try {
        const [l, r] = await Promise.all([
          api(
            "/invoices?" +
              new URLSearchParams({
                status: queue ? "ready_for_approval" : status,
                q,
                sort,
                page: String(page),
              }),
          ),
          api("/overview"),
        ]);
        if (live) {
          set(l);
          report(r);
          if (
            l.some((x: Invoice) => ["queued", "processing"].includes(x.status))
          )
            timer = window.setTimeout(load, 750);
        }
      } catch (e) {
        if (live) fail(String(e));
      }
    }
    if (!id) load();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [queue, q, status, sort, page, id, stamp]);
  async function upload(files: File[]) {
    if (!files.length) return;
    navigate("Invoices");
    wait(true);
    const errors = [];
    for (const f of files) {
      const data = new FormData();
      data.append("file", f);
      say("Uploading " + f.name);
      try {
        await api("/invoices", data);
        reload((v) => v + 1);
      } catch (e) {
        errors.push(f.name + " · " + String(e));
      }
    }
    wait(false);
    say("");
    fail(errors.join("\n"));
  }
  async function send() {
    wait(true);
    fail("");
    try {
      const data = await api("/exports", { ids: selected, format });
      if (data instanceof Blob)
        download(
          data,
          (data as Blob & { filename?: string }).filename ?? "invoices." + format,
        );
      say(data.status ?? "Export downloaded");
      pick([]);
      reload((v) => v + 1);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const metrics = [
    {
      name: "Needs review",
      n: stats?.review,
      icon: TriangleAlert,
      cls: "orange",
      status: "needs_review",
    },
    {
      name: "Ready for approval",
      n: stats?.ready,
      icon: Inbox,
      cls: "blue",
      status: "ready_for_approval",
    },
    {
      name: "Approved this month",
      n: stats?.approved,
      icon: BadgeCheck,
      cls: "green",
      status: "approved_this_month",
    },
  ];
  const table = (
    <div className="panel ledger">
      <div className="row between tablehead">
        <h2>
          {dashboard
            ? "Recent invoices"
            : queue
              ? "Awaiting a decision"
              : "Invoice register"}
        </h2>
        {dashboard ? (
          <button className="link" onClick={() => navigate("Invoices")}>
            View all <ArrowUpRight />
          </button>
        ) : (
          <div className="row">
            <label className="search">
              <Search />
              <input
                aria-label="Search invoices"
                type="search"
                value={q}
                placeholder="Search invoices"
                onChange={(e) => {
                  search(e.target.value);
                  step(1);
                }}
              />
            </label>
            {!queue && (
              <select
                aria-label="Filter status"
                value={status}
                onChange={(e) => {
                  filter(e.target.value);
                  step(1);
                }}
              >
                <option value="">All statuses</option>
                {statuses.map((s) => (
                  <option key={s} value={s}>
                    {statusName(s)}
                  </option>
                ))}
              </select>
            )}
            <select
              value={sort}
              aria-label="Sort invoices"
              onChange={(e) => order(e.target.value)}
            >
              {["newest", "oldest", "supplier", "amount"].map((s) => (
                <option value={s} key={s}>
                  {title(s)}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>
      {!dashboard && !queue && selected.length > 0 && (
        <div className="row px-4 pb-3">
          {selected.length} selected
          <select
            aria-label="Export format"
            value={format}
            onChange={(e) => choose(e.target.value)}
          >
            {[
              "xlsx",
              "csv",
              "json",
              ...(stats?.webhook ? ["webhook"] : []),
            ].map((s) => (
              <option key={s} value={s}>
                {s.toUpperCase()}
              </option>
            ))}
          </select>
          <button className="primary" disabled={busy} onClick={send}>
            Export selected
          </button>
          <button onClick={() => pick([])}>Clear</button>
        </div>
      )}
      {!list ? (
        <p className="empty" role="status">
          Loading invoices…
        </p>
      ) : !list.length ? (
        <div className="empty">
          <Inbox />
          <h3>
            {queue ? "No invoices waiting for approval" : "No invoices found"}
          </h3>
          <p>
            {q || status
              ? "Adjust your search or filter."
              : u.role !== "approver"
                ? "Upload a PDF or image to begin."
                : "Check again when a clerk submits an invoice."}
          </p>
        </div>
      ) : (
        <div
          className="tablewrap"
          role="region"
          aria-label="Invoice list"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th>Invoice</th>
                <th>Supplier</th>
                <th>Issue date</th>
                <th className="num">Amount</th>
                <th>Status</th>
                <th aria-label="Open"></th>
              </tr>
            </thead>
            <tbody>
              {list.slice(0, dashboard ? 6 : 30).map((x) => (
                <tr key={x.id} onClick={() => open(x.id)}>
                  <td>
                    <div className="row flex-nowrap">
                      {!dashboard &&
                      !queue &&
                      ["approved", "exported"].includes(x.status) ? (
                        <input
                          type="checkbox"
                          aria-label={"Select " + x.fields.invoice_number}
                          checked={selected.includes(x.id)}
                          onClick={(e) => e.stopPropagation()}
                          onChange={(e) =>
                            pick(
                              e.target.checked
                                ? [...selected, x.id]
                                : selected.filter((v) => v !== x.id),
                            )
                          }
                        />
                      ) : (
                        <FileText />
                      )}
                      <button className="link" onClick={() => open(x.id)}>
                        {x.fields.invoice_number || x.name}
                      </button>
                    </div>
                  </td>
                  <td dir="auto">{x.fields.supplier || "—"}</td>
                  <td>{x.fields.issue_date || "—"}</td>
                  <td className="num">
                    <span>{x.fields.currency}</span> {amount(x.fields.total)}
                  </td>
                  <td>
                    <Status s={x.phase || x.status} />
                  </td>
                  <td>
                    <ChevronRight />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!dashboard && (
        <div className="row between pager">
          <small>
            {queue
              ? "Open an invoice to check the source and decide."
              : "Select approved or exported invoices to download."}
          </small>
          <div className="row">
            <button disabled={page === 1} onClick={() => step(page - 1)}>
              Previous
            </button>
            {page}
            <button
              disabled={list?.length !== 30}
              onClick={() => step(page + 1)}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
  return (
    <div className="shell">
      <aside className={mobile ? "shown" : ""}>
        <Brand />
        <nav aria-label="Workspace">
          {Object.entries(nav)
            .filter(([k]) => (k !== "Settings" || u.role === "admin") && (k !== "Bank changes" || (!!me.financial_mode && ["admin", "approver"].includes(u.role))))
            .map(([k, Icon]) => (
              <button
                key={k}
                aria-current={screen === k ? "page" : undefined}
                onClick={() => navigate(k)}
              >
                <Icon />
                {k}
                {k === "Approvals" && !!stats?.ready && (
                  <span>{stats.ready}</span>
                )}
              </button>
            ))}
        </nav>
        <div className="profile">
          <div className="row">
            <b className="avatar">{u.label.slice(0, 2).toUpperCase()}</b>
            <div>
              {u.label}
              <small>{title(u.role)}</small>
            </div>
          </div>
          <button onClick={logout}>
            <LogOut />
            Sign out
          </button>
        </div>
      </aside>
      <div className="work">
        <header className="between row">
          <div className="row">
            <button
              className="hamburger icon"
              aria-label="Menu"
              onClick={() => expand(!mobile)}
            >
              <Menu />
            </button>
            <b>{u.demo ? "Sample workspace" : "Accounts payable"}</b>
            <ChevronRight />
            {id ? "Review" : screen}
          </div>
          <div className="row">
            <span className="mode">
              {me.provider === "fake"
                ? "Recorded samples · Fake provider"
                : me.provider === "local"
                  ? "Local OCR · Private"
                  : "Gemini"}
            </span>
            {switchRole && (
              <button onClick={switchRole}>
                Switch to {u.role === "clerk" ? "Approver" : "Clerk"}
              </button>
            )}
          </div>
        </header>
        <main>
          {u.demo ? (
            <p className="notice">
              Use the supplied samples only. This demo uses recorded results.
              The demo never sends files to Gemini.
            </p>
          ) : me.financial_mode ? (
            <p className="notice">
              Financial pilot · {me.provider === "local" ? "Reading stays on the configured server; no external AI service receives files." : "Documents use the configured external provider under administrator-approved data terms."}
              {" "}Review every field and line, match a verified supplier, PO and goods receipts, and use independent approval. No automatic payment.
            </p>
          ) : me.provider === "gemini" ? (
            <p className="notice">
              Uploads go to Google Gemini. Google may use free-tier submissions
              to improve its products. Only bundled fictional sample files are accepted.
            </p>
          ) : (
            <p className="notice">Recorded reading only. Use bundled synthetic files, never real financial documents.</p>
          )}
          {error && (
            <p role="alert" className="whitespace-pre-wrap">
              {error}
            </p>
          )}
          {message && <p role="status">{message}</p>}
          {id ? (
            <Review
              key={id}
              id={id}
              user={u}
              financial={!!me.financial_mode}
              back={() => open("")}
              changed={() =>
                api("/overview")
                  .then(report)
                  .catch(() => {})
              }
              prev={list && idx > 0 ? () => open(list[idx - 1].id) : undefined}
              next={
                list && idx < list.length - 1
                  ? () => open(list[idx + 1].id)
                  : undefined
              }
            />
          ) : screen === "Quality" ? (
            <Quality />
          ) : screen === "Bank changes" ? (
            <BankChanges role={u.role} />
          ) : screen === "Settings" ? (
            <Settings gemini={me.provider === "gemini"} />
          ) : screen === "Suppliers" || screen === "Purchase orders" || screen === "Goods receipts" ? (
            <Catalog
              key={screen}
              kind={screen === "Suppliers" ? "suppliers" : screen === "Goods receipts" ? "receipts" : "orders"}
              admin={u.role === "admin"}
            />
          ) : (
            <>
              <div className="row between heading">
                <div>
                  <h1>{screen}</h1>
                  <p>
                    {dashboard
                      ? "Review exceptions and track approved spend."
                      : queue
                        ? "Check amounts, evidence and purchase orders."
                        : "PDF, JPG or PNG · Up to 10 MB and 10 pages per file"}
                  </p>
                </div>
                {u.role !== "approver" && !queue && (
                  <label className="upload primary">
                    <Upload />
                    Upload invoices
                    <input
                      disabled={busy}
                      type="file"
                      multiple
                      accept=".jpg,.jpeg,.png,.pdf"
                      onChange={(e) => {
                        upload(Array.from(e.target.files || []));
                        e.target.value = "";
                      }}
                    />
                  </label>
                )}
              </div>
              {!dashboard && !queue && u.demo && (
                <div className="row samples">
                  Try a sample{" "}
                  {["clean", "correct", "instructions"].map((n) => (
                    <button
                      disabled={busy}
                      key={n}
                      onClick={async () => {
                        try {
                          const r = await fetch("/samples/" + n + ".pdf");
                          await upload([
                            new File([await r.blob()], n + ".pdf"),
                          ]);
                        } catch (e) {
                          fail(String(e));
                        }
                      }}
                    >
                      {n === "correct"
                        ? "Subtotal error"
                        : n === "clean"
                          ? "Clean PDF"
                          : "Instruction test"}
                    </button>
                  ))}
                </div>
              )}
              {dashboard && stats && (
                <div className="metrics">
                  {metrics.map((m) => (
                    <button
                      key={m.name}
                      className={"panel metric " + m.cls}
                      onClick={() => navigate("Invoices", m.status)}
                    >
                      <div>
                        <span>{m.name}</span>
                        <strong>{m.n}</strong>
                      </div>
                      <i>
                        <m.icon />
                      </i>
                    </button>
                  ))}
                </div>
              )}
              {table}
              {dashboard && stats && (
                <div className="metrics summary">
                  <div className="panel">
                    <h2>Approved totals</h2>
                    {stats.totals.map((t) => (
                      <p key={t.currency} className="row between">
                        {t.currency}
                        <b>{amount(t.total)}</b>
                      </p>
                    ))}
                    {!stats.totals.length && <p>No approved amounts.</p>}
                  </div>
                  <div className="panel">
                    <h2>Common problems</h2>
                    {stats.problems.map((t) => (
                      <p key={t.code} className="row between">
                        {title(t.code)}
                        <b>{t.count}</b>
                      </p>
                    ))}
                    {!stats.problems.length && <p>No issues recorded.</p>}
                  </div>
                  <div className="panel">
                    <h2>Processing</h2>
                    <p className="row between">
                      <Timer /> Mean time{" "}
                      <b>{stats.seconds ? stats.seconds + " s" : "—"}</b>
                    </p>
                    <p className="row between">
                      <Coins /> Est. AI cost{" "}
                      <b>{stats.cost ? "$" + stats.cost : "Unavailable"}</b>
                    </p>
                  </div>
                </div>
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
