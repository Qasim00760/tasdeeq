export const brand = "Tasdeeq";
export const base = (import.meta.env.VITE_API_URL || "") + "/api/v1";
export const headers = () => ({
  Authorization: "Bearer " + sessionStorage.getItem("token"),
});
export async function api(path: string, data?: unknown, method?: string) {
  const form = data instanceof FormData;
  const r = await fetch(base + path, {
    method: method ?? (data ? "POST" : "GET"),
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
  return r.headers.get("content-type")?.includes("application/json")
    ? r.json()
    : r.blob();
}
export function amount(v?: string | null) {
  if (!v) return "—";
  const [a, b = ""] = v.split(".");
  return a.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + "." + b.padEnd(2, "0");
}
