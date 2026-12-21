import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import { ReviewDecision } from "./Review";

function render(overrides: Partial<Parameters<typeof ReviewDecision>[0]> = {}) {
  return renderToStaticMarkup(
    <ReviewDecision
      invoice={ready}
      user={{ actor: "second", role: "approver" }}
      reason="Checked document"
      busy={false}
      note={vi.fn()}
      decide={vi.fn()}
      {...overrides}
    />,
  );
}
const ready = {
  status: "ready_for_approval",
  uploader: "clerk",
  approvals: [],
  history: [],
};

test.each(["clerk", "admin"])("%s cannot see the approval controls", (role) => {
  expect(render({ user: { actor: "second", role } })).toBe("");
});
test.each([
  "needs_review",
  "failed",
  "approved",
  "exported",
  "rejected",
  "queued",
  "processing",
])("no decisions in %s", (status) => {
  expect(render({ invoice: { ...ready, status } })).toBe("");
});
test("a blank comment and a pending request each disable both buttons", () => {
  for (const options of [{ reason: "   " }, { busy: true }])
    expect(render(options).match(/<button[^>]*disabled/g)).toHaveLength(2);
});
test.each(["Uploaded", "Edited", "Override"])(
  "a participant who %s cannot approve",
  (action) => {
    const invoice = {
      ...ready,
      uploader: action === "Uploaded" ? "second" : "clerk",
      history: [{ action, actor: "second" }],
    };
    expect(render({ invoice })).toMatch(/<button[^>]*disabled[^>]*>Approve/);
    expect(render({ invoice })).toContain("independent approver");
  },
);
test("a first voter must wait, a distinct second approver can decide", () => {
  const invoice = { ...ready, approvals: [{ actor: "first" }] };
  const page = render({ invoice, user: { role: "approver", actor: "first" } });
  expect(page).toContain("Awaiting second approval");
  expect(page).not.toContain("<button");
  const second = render({ invoice });
  expect(second).toContain(">Approve</button>");
  expect(second).not.toContain("disabled");
});
