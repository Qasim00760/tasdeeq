import { useEffect, useState } from "react";
import { api } from "./api";
import { title } from "./Review";
const iKey = (d: Entry) => [d.name, d.po, d.sku].join(":");
type Entry = {
  name: string;
  po?: string;
  sku?: string;
  number: string;
  supplier: string;
  country: string;
  currency: string;
  lines?: Record<string, string>[];
};
export default function Catalog({
  kind,
  admin,
}: {
  kind: string;
  admin: boolean;
}) {
  const [data, set] = useState<Entry[]>(),
    [msg, info] = useState(""),
    [page, go] = useState(1);
  const path = "/catalog/" + kind;
  const load = () =>
    api(path + "?page=" + page)
      .then(set)
      .catch((e) => info(e.message));
  useEffect(() => {
    load();
  }, [kind, page]);
  return (
    <>
      <div className="row between">
        <h1>{kind === "orders" ? "Purchase orders" : kind === "receipts" ? "Goods receipts" : "Suppliers"}</h1>
        <div className="row">
          <a className="btn" href={"/" + kind + ".csv"} download>
            CSV template
          </a>
          {admin && (
            <label>
              Import CSV
              <input
                type="file"
                accept=".csv"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  const form = new FormData();
                  form.append("file", f);
                  e.target.value = "";
                  try {
                    const res = await api(path, form);
                    info(res.count + " rows imported");
                    load();
                  } catch (err) {
                    info(String(err));
                  }
                }}
              />
            </label>
          )}
        </div>
      </div>
      <p role="status" className="whitespace-pre-wrap">
        {msg}
      </p>
      <div className="panel p-4">
        {!data
          ? "Loading…"
          : !data.length
            ? "No records on this page."
            : data.map((d) => (
                <details className="event" key={kind === "receipts" ? iKey(d) : d.name || d.number}>
                  <summary>
                    <bdi>{d.name || d.number}</bdi> ·{" "}
                    {kind === "receipts" ? "Verified receipt record" : d.country || d.supplier + " · " + d.currency}
                  </summary>
                  {(d.lines || [d]).map((r, i) => (
                    <dl key={i} className="fields p-4">
                      {Object.entries(r)
                        .filter(([k]) => k !== "organization_id")
                        .map(([k, v]) => (
                          <div key={k}>
                            <dt>{title(k)}</dt>
                            <dd dir="auto">{String(v || "—")}</dd>
                          </div>
                        ))}
                    </dl>
                  ))}
                </details>
              ))}
      </div>
      <div className="row mt-3">
        <button disabled={page === 1} onClick={() => go(page - 1)}>
          Previous
        </button>
        {page}
        <button disabled={data?.length !== 30} onClick={() => go(page + 1)}>
          Next
        </button>
      </div>
    </>
  );
}
