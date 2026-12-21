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
      .then((r) => r.json())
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
