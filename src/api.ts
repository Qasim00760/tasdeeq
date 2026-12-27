export const brand = "Tasdeeq";
export const base = (import.meta.env.VITE_API_URL || "") + "/api/v1";
export const headers = () => ({
  Authorization: "Bearer " + sessionStorage.getItem("token"),
});
export async function api(path: string, data?: unknown, method?: string, signal?: AbortSignal) {
  const form = data instanceof FormData;
  const r = await fetch(base + path, {
    method: method ?? (data ? "POST" : "GET"),
    signal,
    headers: {
      ...headers(),
      ...(form ? {} : { "Content-Type": "application/json" }),
    },
    body: form ? data : JSON.stringify(data),
  });
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => null))?.error?.message ??
        "Unable to reach the service.",
    );
  if (r.headers.get("content-type")?.includes("application/json")) return r.json();
  // The server assigns a stable reference to private finance XLSX batches.
  // Restrict filename parsing to this application's known export names.
  const filename = r.headers
    .get("content-disposition")
    ?.match(/^attachment; filename="(invoices(?:-[a-f0-9]{24})?\.(?:xlsx|csv|json))"$/)?.[1];
  return Object.assign(await r.blob(), { filename });
}
export function amount(v?: string | null) {
  if (!v) return "—";
  const [a, b = ""] = v.split(".");
  return a.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + "." + b.padEnd(2, "0");
}
