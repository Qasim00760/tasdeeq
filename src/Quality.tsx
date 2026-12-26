import { useState, useEffect } from "react";
type Results = Record<string, Record<string, string>>;
type Report = {
  description: string;
  state: string;
  baseline: Results;
  gemini: Results;
};
export default function Quality() {
  const [report, set] = useState<Report>(),
    [error, fail] = useState(false);
  useEffect(() => {
    fetch("/quality.json")
      .then((r) => {
        if (!r.ok) throw new Error("Report unavailable");
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!report)
    return (
      <p role="status">
        {error ? "Report unavailable." : "Loading evaluation…"}
      </p>
    );
  return (
    <>
      <h1>Quality</h1>
      <p className="mt-2">
        Synthetic test results, not measured live customer accuracy. Ready means
        eligible for independent human approval, not approved or paid.
      </p>
      {report.gemini.All && (
        <div className="metrics my-5" aria-label="Key quality indicators">
          {[
            {
              label: "Key field accuracy",
              value: report.gemini.All["Ten key fields combined"],
              description: "Ten fields, all held-out samples",
            },
            {
              label: "Arabic key field accuracy",
              value: report.gemini.ar?.["Ten key fields combined"],
              description: "Arabic-only invoices",
            },
            {
              label: "Wrong cases reaching ready",
              value: report.gemini.All["Wrong reaching ready"],
              description: "Lower is better. Human approval is still required.",
            },
            {
              label: "Clean cases reaching ready",
              value: report.gemini.All["Clean reaching ready"],
              description: "Review burden on exact, issue-free cases",
            },
          ].map((metric) => (
            <div className="panel metric p-4" key={metric.label}>
              <span>{metric.label}</span>
              <strong>{metric.value ?? "N/A"}</strong>
              <small>{metric.description}</small>
            </div>
          ))}
        </div>
      )}
      <div className="panel p-5 my-5">
        <h2>Gemini · {report.state}</h2>
        <p className="whitespace-pre-line mt-3">{report.description}</p>
      </div>
      {(["gemini", "baseline"] as const).map((k) => {
        const group = report[k];
        if (!group.All) return null;
        return (
          <section className="panel my-3" key={k}>
            <h2 className="p-4">
              {k === "baseline" ? "Text-layer baseline" : "Gemini"}
            </h2>
            <div
              className="tablewrap"
              role="region"
              aria-label="Evaluation results"
              tabIndex={0}
            >
              <table>
                <thead>
                  <tr>
                    <th>Metric</th>
                    {Object.keys(group).map((col) => (
                      <th key={col}>{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.keys(group.All).map((metric) => (
                    <tr key={metric}>
                      <th>{metric}</th>
                      {Object.entries(group).map(([col, values]) => (
                        <td key={col}>{values[metric] ?? "N/A (0)"}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        );
      })}
    </>
  );
}
