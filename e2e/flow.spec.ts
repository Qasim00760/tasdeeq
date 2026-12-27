import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
const btn = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
async function nav(p: Page, name: string) {
  if (
    (await btn(p, "Menu").isVisible()) &&
    !(await p.getByRole("navigation").isVisible())
  )
    await btn(p, "Menu").click();
  await p
    .getByRole("navigation")
    .getByRole("button", { name: new RegExp("^" + name) })
    .click();
}
async function enter(p: Page) {
  await p.goto("/");
  await btn(p, "Enter as Clerk").click();
  await expect(p.getByText("Recent invoices")).toBeVisible();
}
test("mixed upload, review by keyboard, approval, export and history", async ({
  page: p,
}) => {
  await enter(p);
  await p
    .locator("input[type=file]")
    .setInputFiles([
      "public/samples/clean.pdf",
      "public/samples/correct.pdf",
      "public/samples/instructions.pdf",
    ]);
  await expect(p.locator("tr").filter({ hasText: "INV-201" })).toContainText(
    "Ready for approval",
    { timeout: 15000 },
  );
  await expect(p.locator("tr").filter({ hasText: "INV-203" })).toContainText(
    "Ready for approval",
    { timeout: 15000 },
  );
  await expect(p.locator("tr").filter({ hasText: "INV-202" })).toContainText(
    "Needs review",
  );
  await btn(p, "INV-202").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByText(/Line items add up/)).toBeVisible();
  for (
    let i = 0;
    i < 35 &&
    !(await p
      .getByLabel("Subtotal", { exact: true })
      .evaluate((el) => document.activeElement === el));
    i++
  )
    await p.keyboard.press("Tab");
  await expect(p.getByLabel("Subtotal", { exact: true })).toBeFocused();
  await expect(p.locator(".source")).toContainText("870");
  await p.keyboard.press("Control+a");
  await p.keyboard.type("840");
  await p.keyboard.press("Control+Enter");
  await expect(p.locator(".badge")).toContainText("Ready for approval");
  await btn(p, "History").click();
  await expect(p.getByText(/Edited ·/)).toBeVisible();
  await btn(p, "Switch to Approver").click();
  await btn(p, "INV-202").click();
  const queue = p.getByRole("button", { name: /^Approvals/ });
  const waiting = Number((await queue.innerText()).match(/\d+/)![0]);
  await p.getByLabel("Decision comment").fill("Verified printed subtotal");
  await btn(p, "Approve").click();
  await expect(p.locator(".badge")).toHaveText("Approved");
  await expect(queue).toContainText(String(waiting - 1));
  await nav(p, "Invoices");
  await p.getByLabel("Select INV-202").check();
  const file = p.waitForEvent("download");
  await btn(p, "Export selected").click();
  expect((await file).suggestedFilename()).toBe("invoices.xlsx");
  await expect(p.locator("tr").filter({ hasText: "INV-202" })).toContainText(
    "Exported",
  );
  await btn(p, "INV-202").click();
  await btn(p, "History").click();
  await expect(p.getByText(/Exported ·/)).toBeVisible();
  await expect(
    p.getByText(/Demo approver · Verified printed subtotal/i),
  ).toBeVisible();
});
for (const width of [1440, 768, 375]) {
  test(
    "screen and accessibility checks " + width,
    async ({ page: p }, info) => {
      await p.setViewportSize({ width, height: 960 });
      const errors: string[] = [];
      async function inspect(name: string) {
        await p.evaluate(() => document.fonts.ready);
        await p.evaluate(() =>
          Promise.all(Array.from(document.images).map((i) => i.decode())),
        );
        await p.screenshot({
          path: info.outputPath(name + ".png"),
          fullPage: true,
        });
        if (
          process.env.CAPTURE === "1" &&
          width === 1440 &&
          ["review", "overview"].includes(name)
        )
          await p.screenshot({ path: "public/" + name + ".png" });
        const overflow = await p.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        if (overflow) errors.push(name + ": overflow");
        const { violations } = await new AxeBuilder({ page: p })
          .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
          .analyze();
        for (const v of violations)
          if (["serious", "critical"].includes(v.impact || ""))
            errors.push(
              [name, v.id, v.nodes[0].target, v.nodes[0].failureSummary].join(
                " ",
              ),
            );
      }
      await p.goto("/");
      await inspect("public");
      await enter(p);
      await inspect("overview");
      await nav(p, "Invoices");
      await btn(p, "INV-204").waitFor();
      await inspect("invoices");
      await btn(p, "INV-204").click();
      await p.locator(".sheet img").waitFor();
      await inspect("review");
      for (const screen of [
        "Suppliers",
        "Purchase orders",
        "Quality",
        "Approvals",
      ]) {
        await nav(p, screen);
        await p.getByRole("heading", { name: screen, exact: true }).waitFor();
        if (screen === "Quality")
          await expect(p.getByText("Text-layer baseline")).toBeVisible();
        if (screen === "Purchase orders" || screen === "Suppliers")
          await p.locator("summary").first().waitFor();
        await inspect(screen);
      }
      const token = execFileSync("python", ["-m", "tests.browser_admin"], {
        encoding: "utf8",
      }).trim();
      await p.evaluate((t) => sessionStorage.setItem("token", t), token);
      await p.reload();
      await p.locator(".work header").waitFor();
      await nav(p, "Settings");
      await btn(p, "Save settings").waitFor();
      await inspect("settings");
      expect(errors).toEqual([]);
    },
  );
}

test("dashboard filters, review controls, catalog and sign out", async ({
  page: p,
}) => {
  await enter(p);
  await p.getByRole("button", { name: /Approved this month/ }).click();
  await expect(p.getByLabel("Filter status")).toHaveValue(
    "approved_this_month",
  );
  await expect(p.locator("tbody tr")).toHaveCount(1);
  await p.getByLabel("Filter status").selectOption("");
  await p.getByLabel("Search invoices").fill("204");
  await btn(p, "INV-204").click();
  await btn(p, "Zoom in").click();
  await expect(p.locator(".tools")).toContainText("125%");
  await btn(p, "Zoom out").click();
  await btn(p, "Rotate").click();
  await expect(p.locator(".sheet")).toHaveCSS(
    "transform",
    "matrix(0, 1, -1, 0, 0, 0)",
  );
  const file = p.waitForEvent("download");
  await btn(p, "Download original").click();
  expect((await file).suggestedFilename()).toBe("review.pdf");
  await btn(p, "Lines").click();
  await btn(p, "Add line").click();
  await expect(p.locator("legend")).toHaveCount(2);
  await btn(p, "Remove line").last().click();
  await expect(p.locator("legend")).toHaveCount(1);
  await btn(p, "Checks (3)").click();
  await p.getByText("Compared values").first().click();
  await btn(p, "Back to list").click();
  await nav(p, "Purchase orders");
  await p.locator("summary").first().click();
  await expect(p.getByText("Archive boxes")).toBeVisible();
  await nav(p, "Suppliers");
  await p.locator("summary").first().click();
  await expect(p.getByText("XX00SAMPLE").first()).toBeVisible();
  await btn(p, "Sign out").click();
  await expect(btn(p, "Enter as Clerk")).toBeVisible();
});

test("private structured invoice, receipt hold, full review and independent export", async ({ page: p }) => {
  const setup = JSON.parse(execFileSync("python", ["-m", "tests.browser_finance"], { encoding: "utf8" }));
  try {
    await p.goto("/");
    await p.evaluate((token) => sessionStorage.setItem("token", token), setup.admin);
    await p.reload();
    await expect(p.getByText(/Financial pilot/)).toBeVisible();
    await p.locator("input[type=file]").setInputFiles(setup.file);
    await expect(p.locator("tr").filter({ hasText: "TEST-001" })).toContainText("Needs review", { timeout: 30000 });
    await btn(p, "TEST-001").click();
    await expect(p.getByText(/exceeds received, uninvoiced quantity/)).toBeVisible();
    await p.getByLabel(/I checked the full original invoice/).check();
    await btn(p, "Save & recheck").click();
    await expect(p.getByText(/Saved · Needs review/)).toBeVisible();
    await nav(p, "Goods receipts");
    await p.locator("input[type=file]").setInputFiles({
      name:"receipts.csv", mimeType:"text/csv",
      buffer:Buffer.from("reference,po,sku,received_on,quantity\nGRN-UI-001,PO-82,BX1,2026-03-09,2")
    });
    await expect(p.getByText("1 rows imported")).toBeVisible();
    await nav(p, "Invoices");
    await btn(p, "TEST-001").click();
    await p.getByLabel(/I checked the full original invoice/).check();
    await btn(p, "Save & recheck").click();
    await expect(p.locator(".badge")).toHaveText("Ready for approval");
    await p.evaluate((token) => sessionStorage.setItem("token", token), setup.approver);
    await p.reload();
    await btn(p, "TEST-001").click();
    await p.getByLabel("Decision comment").fill("Synthetic independent approval test");
    await btn(p, "Approve").click();
    await expect(p.locator(".badge")).toHaveText("Approved");
    await nav(p, "Invoices");
    await p.getByLabel("Select TEST-001").check();
    const file = p.waitForEvent("download");
    await btn(p, "Export selected").click();
    expect((await file).suggestedFilename()).toMatch(/^invoices-[a-f0-9]{24}\.xlsx$/);
    await expect(p.locator("tr").filter({ hasText: "TEST-001" })).toContainText("Exported");
    await nav(p, "Bank changes");
    await expect(p.getByRole("heading", {name:"Supplier bank changes"})).toBeVisible();
  } finally {
    execFileSync("python", ["-m", "tests.browser_finance", "cleanup", setup.org]);
  }
});

test("private Arabic raster scan, manual lines, receipt match and reconciled XLSX", async ({ page: p }) => {
  const setup = JSON.parse(execFileSync("python", ["-m", "tests.browser_finance", "scan"], { encoding: "utf8" }));
  try {
    await p.goto("/");
    await p.evaluate((token) => sessionStorage.setItem("token", token), setup.admin);
    await p.reload();
    await expect(p.getByText(/Financial pilot/)).toBeVisible();
    await p.locator("input[type=file]").setInputFiles(setup.file);
    await expect(p.locator("tbody tr")).toHaveCount(1);
    await expect(p.locator("tbody tr").first()).toContainText("Needs review", { timeout: 60000 });
    await p.locator("tbody tr button.link").click();
    await expect(p.locator(".sheet img")).toBeVisible();
    const fields = {
      "Invoice number": "SCAN-901", "Issue date": "2026-03-10",
      "Supplier": "Wadi Paper", "Tax number": "300000000000003",
      "PO number": "PO-82", "Currency": "SAR", "Type": "invoice",
      "Subtotal": "1200", "Tax rate": "15", "Tax amount": "180", "Total": "1380",
      "Tax mode": "exclusive", "Due date": "", "Issue time": "",
      "Original invoice": "", "Supplier ar": "", "Address": "", "IBAN": "",
      "Buyer": "", "Buyer tax number": "", "Discount": "", "Shipping": "",
      "Amount due": "", "Language": "bilingual",
    };
    // All values come from the fictional printed source, not OCR guesses.
    for (const [label, value] of Object.entries(fields)) {
      await p.getByLabel(label, { exact: true }).fill(value);
    }
    await btn(p, "Lines").click();
    await expect(p.locator("legend")).toHaveCount(0);
    await btn(p, "Add line").click();
    const line = {
      "Description": "صناديق أرشيف", "SKU": "BX1", "Quantity": "2",
      "Unit price": "600", "Line total": "1200", "Tax rate": "15",
    };
    for (const [label, value] of Object.entries(line)) {
      await p.getByLabel(label, { exact: true }).fill(value);
    }
    await p.getByLabel(/I checked the full original invoice/).check();
    await btn(p, "Save & recheck").click();
    await expect(p.locator(".badge")).toHaveText("Needs review");
    await expect(p.getByText(/Saved · Needs review/)).toBeVisible();
    await btn(p, "Fields").click();
    await expect(p.getByText(/exceeds received, uninvoiced quantity/)).toBeVisible();
    await nav(p, "Goods receipts");
    await p.locator("input[type=file]").setInputFiles({
      name: "scan-receipts.csv", mimeType: "text/csv",
      buffer: Buffer.from("reference,po,sku,received_on,quantity\nGRN-SCAN-901,PO-82,BX1,2026-03-09,2"),
    });
    await expect(p.getByText("1 rows imported")).toBeVisible();
    await nav(p, "Invoices");
    await btn(p, "SCAN-901").click();
    await p.getByLabel(/I checked the full original invoice/).check();
    await btn(p, "Save & recheck").click();
    await expect(p.locator(".badge")).toHaveText("Ready for approval");
    await p.evaluate((token) => sessionStorage.setItem("token", token), setup.approver);
    await p.reload();
    await btn(p, "SCAN-901").click();
    await p.getByLabel("Decision comment").fill("Fictional independent source review");
    await btn(p, "Approve").click();
    await expect(p.locator(".badge")).toHaveText("Approved");
    await nav(p, "Invoices");
    await p.getByLabel("Select SCAN-901").check();
    const file = p.waitForEvent("download");
    await btn(p, "Export selected").click();
    const download = await file;
    expect(download.suggestedFilename()).toMatch(/^invoices-[a-f0-9]{24}\.xlsx$/);
    const path = await download.path();
    expect(path).not.toBeNull();
    execFileSync("python", ["-m", "tests.browser_finance", "verify-export", path!, download.suggestedFilename()]);
    await expect(p.locator("tbody tr")).toContainText("Exported");
  } finally {
    execFileSync("python", ["-m", "tests.browser_finance", "cleanup", setup.org]);
  }
});

test("expired public demo opens a fresh approver workspace on first click", async ({ page: p }) => {
  await p.goto("/");
  await p.evaluate(() => sessionStorage.setItem("workspace", "expired-fixture-key"));
  await btn(p, "Enter as Approver").click();
  await expect(p.getByText("Your previous sample workspace expired. A fresh demo is open.")).toBeVisible();
  await expect(p.getByRole("heading", { name: "Approvals", exact: true })).toBeVisible();
  await expect(p.getByRole("button", { name: "Switch to Clerk", exact: true })).toBeVisible();
  expect(await p.evaluate(() => sessionStorage.getItem("workspace"))).not.toBe("expired-fixture-key");
});

test("approver can retry the same unavailable original without losing review context", async ({ page: p }) => {
  await p.setViewportSize({ width: 375, height: 960 });
  await p.goto("/");
  await btn(p, "Enter as Approver").click();
  await expect(p.getByRole("heading", { name: "Approvals", exact: true })).toBeVisible();

  let previewRequests = 0, ticketRequests = 0, recordRequests = 0, decisions = 0;
  p.on("request", (request) => {
    const url = new URL(request.url());
    if (/\/api\/v1\/invoices\/[^/]+\/ticket$/.test(url.pathname) && url.searchParams.get("page") === "1")
      ticketRequests++;
    if (/\/api\/v1\/invoices\/[^/]+$/.test(url.pathname) && request.method() === "GET")
      recordRequests++;
    if (url.pathname.endsWith("/decision")) decisions++;
  });
  // Let the ticket, invoice and ultimately the verified original routes run
  // normally. Simulate two temporary source-rendering failures only.
  await p.route("**/api/v1/files/**", async (route) => {
    if (new URL(route.request().url()).searchParams.get("page") !== "1") {
      await route.continue();
      return;
    }
    previewRequests++;
    if (previewRequests <= 2)
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ error: { message: "Original temporarily unavailable. Try again." } }),
      });
    else await route.continue();
  });
  await btn(p, "INV-205").focus();
  await p.keyboard.press("Enter");
  const viewer = p.getByRole("region", { name: "Document viewer" });
  const unavailable = viewer.getByRole("alert");
  const retry = viewer.getByRole("button", { name: "Retry preview" });
  await expect(unavailable).toContainText("Source preview unavailable");
  await expect(unavailable).toContainText("Original temporarily unavailable");
  await expect(viewer.getByText("Loading document…")).toHaveCount(0);
  await expect(viewer.getByRole("img")).toHaveCount(0);
  await expect(p.locator(".badge")).toHaveText("Ready for approval");
  const comment = p.getByLabel("Decision comment");
  await comment.fill("Independent review notes retained");
  await btn(p, "Zoom in").click();
  await btn(p, "Rotate").click();
  await p.getByLabel("Total", { exact: true }).focus();
  await expect(p.locator(".source")).toContainText("Total");

  await retry.focus();
  await p.keyboard.press("Enter");
  await expect(unavailable).toContainText("Source preview unavailable");
  await expect.poll(() => previewRequests).toBe(2);
  await expect(viewer.getByText("Loading document…")).toHaveCount(0);
  await expect(comment).toHaveValue("Independent review notes retained");

  await retry.focus();
  await p.keyboard.press("Enter");
  const image = viewer.getByRole("img", { name: "Invoice page 1" });
  await expect(image).toBeVisible();
  await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  await expect(unavailable).toHaveCount(0);
  await expect(comment).toHaveValue("Independent review notes retained");
  await expect(p.locator(".tools")).toContainText("125%");
  await expect(p.locator(".sheet")).toHaveCSS("transform", "matrix(0, 1, -1, 0, 0, 0)");
  await expect(p.locator(".source")).toContainText("Total");
  await expect(p.locator(".badge")).toHaveText("Ready for approval");
  expect(ticketRequests).toBe(3);
  expect(previewRequests).toBe(3);
  expect(recordRequests).toBe(1);
  expect(decisions).toBe(0);
});
