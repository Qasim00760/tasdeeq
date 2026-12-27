import { useEffect, useState } from "react";
import { api } from "./api";

type Change = {
  id: string;
  supplier: string;
  old_iban: string | null;
  new_iban: string;
  status: string;
  requested_by: string;
  request_reason: string;
  decision_reason: string | null;
  created_at: string;
};

export default function BankChanges({ role }: { role: string }) {
  const [records, set] = useState<Change[]>();
  const [message, say] = useState("");
  const [busy, wait] = useState(false);
  const [pending, select] = useState("");
  const [verified, verify] = useState(false);
  const [reason, note] = useState("");
  const load = () =>
    api("/bank-changes")
      .then(set)
      .catch((e) => say(String(e)));
  useEffect(() => {
    load();
  }, []);
  async function resolve(approve: boolean) {
    wait(true);
    try {
      await api("/bank-changes/" + pending + "/decision", {
        approve,
        reason,
        verified_independently: verified,
      });
      say(approve ? "Bank change approved and master updated." : "Bank change rejected.");
      select("");
      await load();
    } catch (e) {
      say(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <h1>Supplier bank changes</h1>
      <p className="notice">
        Never validate new banking instructions using contact details on the change request.
        Verify the supplier through an established independent channel. An administrator requests a change
        and a different approver must verify it. Pending requests hold affected invoices and exports.
      </p>
      <p role="status">{message}</p>
      {role === "admin" && (
        <form
          className="panel p-5 my-4"
          onSubmit={async (e) => {
            e.preventDefault();
            const form = e.currentTarget;
            wait(true);
            try {
              await api("/bank-changes", Object.fromEntries(new FormData(form)));
              form.reset();
              say("Request recorded for independent verification.");
              await load();
            } catch (err) {
              say(String(err));
            } finally {
              wait(false);
            }
          }}
        >
          <h2>Request an account update</h2>
          <label>Exact supplier master name<input name="supplier" required maxLength={250} /></label>
          <label>New IBAN<input name="iban" required maxLength={100} autoComplete="off" /></label>
          <label>Reason and internal evidence reference<input name="reason" required minLength={10} maxLength={1500} /></label>
          <button type="submit" className="primary" disabled={busy}>Request independent review</button>
        </form>
      )}
      <section className="panel p-5 my-4">
        <h2>Change history</h2>
        {!records ? <p>Loading…</p> : !records.length ? <p>No changes recorded.</p> : records.map((x) => (
          <details className="event" key={x.id}>
            <summary>{x.supplier} · {x.status}</summary>
            <dl className="fields p-4">
              <div><dt>Previous IBAN</dt><dd>{x.old_iban || "None"}</dd></div>
              <div><dt>Proposed IBAN</dt><dd>{x.new_iban}</dd></div>
              <div><dt>Request reference</dt><dd>{x.request_reason}</dd></div>
              <div><dt>Decision reference</dt><dd>{x.decision_reason || "Pending"}</dd></div>
            </dl>
            {role === "approver" && x.status === "pending" && (
              pending === x.id ? (
                <div className="p-4">
                  <label>Independent verification evidence reference or rejection reason
                    <input value={reason} onChange={(e) => note(e.target.value)} maxLength={1500} />
                  </label>
                  <label><input type="checkbox" checked={verified} onChange={(e) => verify(e.target.checked)} /> Confirmed via an independently established supplier contact.</label>
                  <div className="row">
                    <button className="primary" disabled={busy || !verified || reason.trim().length < 10} onClick={() => resolve(true)}>Approve bank change</button>
                    <button disabled={busy || reason.trim().length < 10} onClick={() => resolve(false)}>Reject change</button>
                  </div>
                </div>
              ) : (
                <button onClick={() => { select(x.id); verify(false); note(""); }}>Review change</button>
              )
            )}
          </details>
        ))}
      </section>
    </>
  );
}
