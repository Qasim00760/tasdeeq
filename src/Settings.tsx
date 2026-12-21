import { useEffect, useState } from "react";
import { api } from "./api";
import { title } from "./Review";
type Config = {
  rules: Record<string, string>[];
  approval: string;
  quantity: string;
  price: string;
  webhook: string;
};
type Member = { label: string; role: string; actor: string };
function GeminiTest() {
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState("");
  async function check() {
    setRunning(true);
    setResult("Reading sample invoice…");
    try {
      const test = await api("/settings/test-gemini", {});
      setResult(
        test.matched
          ? `Connected. ${test.model} read INV-201 correctly.`
          : "Gemini responded but the invoice number did not match INV-201.",
      );
    } catch (err) {
      setResult(String(err));
    } finally {
      setRunning(false);
    }
  }
  return (
    <section className="panel p-5 my-4">
      <h2>Gemini connection</h2>
      <p>
        This test sends one fictional PDF to Google and uses one request.
        In private workspaces, clerks upload invoices for processing.
      </p>
      <div className="row mt-3">
        <button className="primary" disabled={running} onClick={check}>
          Test Gemini
        </button>
        <span role="status">{result}</span>
      </div>
    </section>
  );
}
export default function Settings({ gemini }: { gemini: boolean }) {
  const [conf, set] = useState<Config>(),
    [members, users] = useState<Member[]>([]),
    [msg, say] = useState("");
  const load = () =>
    api("/settings")
      .then((d) => {
        set(d.config);
        users(d.users);
      })
      .catch((e) => say(e.message));
  useEffect(() => {
    load();
  }, []);
  if (!conf) return <p role="status">{msg || "Loading settings…"}</p>;
  const controls = ["approval", "quantity", "price", "webhook"] as const;
  const labels = [
    "Two approvals above (per currency)",
    "Quantity tolerance",
    "Price tolerance",
    "Webhook HTTPS URL",
  ];
  return (
    <>
      <h1>Settings</h1>
      {gemini && <GeminiTest />}
      <p role="status">{msg}</p>
      <form
        className="panel p-5 my-4"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            set(await api("/settings", conf, "PUT"));
            say("Settings saved");
          } catch (err) {
            say(String(err));
          }
        }}
      >
        <h2>Checks and delivery</h2>
        <div className="fields">
          {controls.map((k, i) => (
            <label key={k}>
              {labels[i]}
              <input
                required={k !== "webhook"}
                value={conf[k]}
                onChange={(e) => set({ ...conf, [k]: e.target.value })}
              />
            </label>
          ))}
        </div>
        <h2>Tax and rounding by effective date</h2>
        <p>Use # for each variable digit in a tax number.</p>
        {conf.rules.map((r, i) => (
          <div className="rules" key={i}>
            {["country", "effective", "rate", "format", "rounding"].map((k) => (
              <label key={k}>
                {title(k)}
                <input
                  required
                  type={k === "effective" ? "date" : "text"}
                  value={r[k]}
                  onChange={(e) =>
                    set({
                      ...conf,
                      rules: conf.rules.map((v, n) =>
                        i === n ? { ...v, [k]: e.target.value } : v,
                      ),
                    })
                  }
                />
              </label>
            ))}
            <button
              type="button"
              onClick={() =>
                set({ ...conf, rules: conf.rules.filter((_, n) => n !== i) })
              }
            >
              Remove
            </button>
          </div>
        ))}
        <div className="row mt-3">
          <button
            type="button"
            onClick={() =>
              set({
                ...conf,
                rules: [
                  ...conf.rules,
                  {
                    country: "SA",
                    effective: "",
                    format: "",
                    rate: "",
                    rounding: "0.02",
                  },
                ],
              })
            }
          >
            Add rule
          </button>
          <button className="primary">Save settings</button>
        </div>
      </form>
      <form
        className="panel p-5"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api(
              "/users",
              Object.fromEntries(new FormData(e.currentTarget)),
              "PUT",
            );
            say("User saved");
            load();
          } catch (err) {
            say(String(err));
          }
        }}
      >
        <h2>Workspace members</h2>
        {members.map((m) => (
          <p key={m.actor} className="event">
            {m.label} · {m.role} <small>{m.actor}</small>
          </p>
        ))}
        <h3>Add or update a member</h3>
        <label>
          Supabase user ID
          <input required name="actor" />
        </label>
        <label>
          Name
          <input name="label" required />
        </label>
        <label>
          Role
          <select name="role">
            <option>clerk</option>
            <option>approver</option>
            <option>admin</option>
          </select>
        </label>
        <button className="primary">Save member</button>
      </form>
    </>
  );
}
