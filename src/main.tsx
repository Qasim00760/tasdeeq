import { createRoot } from "react-dom/client";
import { useState, useEffect } from "react";
import { api, brand } from "./api";
import Desk, { Brand, type Profile } from "./Desk";
import "@fontsource-variable/inter";
import "@fontsource/noto-sans-arabic/arabic-400.css";
import "./style.css";
import { ArrowRight, FileCheck2, ScanLine, ShieldCheck } from "lucide-react";
document.title = brand;
function App() {
  const [me, set] = useState<Profile>(),
    [error, fail] = useState(""),
    [orgs, select] = useState<{ id: string; name: string }[]>([]);
  const [busy, wait] = useState(!!sessionStorage.token);
  const [sign, show] = useState(false);
  async function demo(role: string) {
    wait(true);
    fail("");
    try {
      const r = await api("/demo", {
        role,
        workspace: sessionStorage.workspace,
      });
      sessionStorage.setItem("workspace", r.workspace);
      sessionStorage.setItem("token", r.token);
      const identified = await identify();
      if (identified && r.renewed) fail("Your previous sample workspace expired. A fresh demo is open.");
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  async function identify() {
    try {
      set(await api("/me"));
      return true;
    } catch (e) {
      set(undefined);
      fail(String(e));
      sessionStorage.removeItem("token");
      return false;
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    if (sessionStorage.token) identify();
  }, []);
  async function login(body: object) {
    wait(true);
    fail("");
    try {
      const r = await api("/login", body);
      if (r.organizations) {
        select(r.organizations);
        return;
      }
      sessionStorage.setItem("token", r.token);
      await identify();
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  async function logout() {
    try {
      await api("/logout", {});
    } finally {
      sessionStorage.clear();
      location.reload();
    }
  }
  if (me)
    return (
      <>
        <div role="status">{error}</div>
        <Desk
          key={me.user.org + ":" + me.user.actor}
          me={me}
          logout={logout}
          switchRole={
            me.user.demo
              ? () => demo(me.user.role === "clerk" ? "approver" : "clerk")
              : undefined
          }
        />
      </>
    );
  if (!sign)
    return (
      <div className="landing">
        <header className="row between">
          <Brand />
          <button onClick={() => show(true)}>Sign in</button>
        </header>
        <main>
          <section className="hero">
            <div>
              <span className="eyebrow">
                <ScanLine /> Accounts payable
              </span>
              <h1>
                Check invoices <br />
                before you <em>approve.</em>
              </h1>
              <p>
                Read English and Arabic invoices, compare them with purchase
                orders and trace each correction back to the original document.
              </p>
              <h2>Try the demo</h2>
              <div className="row">
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => demo("clerk")}
                >
                  Enter as Clerk <ArrowRight />
                </button>
                <button disabled={busy} onClick={() => demo("approver")}>
                  Enter as Approver
                </button>
              </div>
              {busy && <p role="status">Opening workspace…</p>}
              {error && <p role="alert">{error}</p>}
              <small>
                Use sample files only. The demo uses recorded results and expires
                after one hour.
              </small>
            </div>
            <figure>
              <img
                src="/review.png"
                alt="Invoice review showing a sample supplier PDF, a subtotal discrepancy and editable fields"
              />
            </figure>
          </section>
          <div className="features">
            <section>
              <ScanLine />
              <h2>Read the source</h2>
              <p>
                Inspect page references, original text and verified PDF
                locations.
              </p>
            </section>
            <section>
              <ShieldCheck />
              <h2>Catch discrepancies</h2>
              <p>
                Check totals, duplicate invoices, changed bank details and
                remaining order quantities.
              </p>
            </section>
            <section>
              <FileCheck2 />
              <h2>Keep approval human</h2>
              <p>
                Separate preparation from sign-off and export approved records
                with an audit trail.
              </p>
            </section>
          </div>
        </main>
      </div>
    );
  return (
    <main>
      <button onClick={() => show(false)}>Back</button>
      <Brand />
      <form
        className="panel p-6 max-w-sm mx-auto"
        onSubmit={(e) => {
          e.preventDefault();
          login(Object.fromEntries(new FormData(e.currentTarget)));
        }}
      >
        <h1>Sign in</h1>
        {error && <p role="alert">{error}</p>}
        <label>
          Email
          <input name="email" type="email" required />
        </label>
        <label>
          Password
          <input name="password" type="password" required />
        </label>
        {!!orgs.length && (
          <label>
            Organization
            <select name="organization_id">
              {orgs.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <button disabled={busy} className="primary">
          Sign in
        </button>
      </form>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
