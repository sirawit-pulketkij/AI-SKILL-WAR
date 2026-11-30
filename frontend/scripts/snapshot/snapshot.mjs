/**
 * Snapshot the running app into design/snapshots/*.html (one standalone, editable file per screen).
 * Needs: `npm run dev` (:3000) and the backend (:8000). Usage: `npm run snapshot`.
 * Env: SNAPSHOT_BASE_URL, SNAPSHOT_DB_PATH, SNAPSHOT_HOUSEHOLD_ID, SNAPSHOT_NOTICE_ID, SNAPSHOT_ONLY=home,admin
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright";
import { clean, scrub, themeFromGlobals } from "./clean.mjs";
import { loadContext, REPO_ROOT } from "./context.mjs";
import { ROUTES, unmet } from "./routes.mjs";

const BASE = (process.env.SNAPSHOT_BASE_URL ?? "http://localhost:3000").replace(/\/$/, "");
const OUT_DIR = resolve(REPO_ROOT, "design/snapshots");
const LOADING = /^(กำลังโหลด|กำลังตรวจสิทธิ์|กำลังเปิดประกาศ)/;
const FREEZE_ID = "snapshot-freeze";

const NEED_HINT = {
  admin: "ADMIN_TOKEN in the repo-root .env",
  household: "a household (create one at /households/new)",
  notice: "a notice run through the pipeline (/admin/notices/new)",
  householdNotice: "a notice run through the pipeline (/admin/notices/new)",
};

/** Runs in the page before any app code. Values arrive as arguments and are never written to disk. */
function seedStorage({ admin, households, active }) {
  try {
    if (admin) sessionStorage.setItem("citycal.admin", admin);
    if (households) localStorage.setItem("citycal.households", households);
    if (active) localStorage.setItem("activeHousehold", active);
  } catch { /* storage unavailable */ }
}

async function capture(page, route, ctx, theme) {
  const path = route.path(ctx);
  await page.goto(BASE + path, { waitUntil: "networkidle", timeout: 30_000 });
  await page.waitForSelector(`${route.ready}, main [role=alert]`, { timeout: 20_000 });
  await page.waitForFunction(
    (re) => ![...document.querySelectorAll("main p, main h1")].some((e) => new RegExp(re).test((e.textContent ?? "").trim())),
    LOADING.source,
    { timeout: 20_000 },
  );
  // Maps: give Leaflet tiles a moment, but do not fail without them.
  if (await page.$(".leaflet-container")) {
    await page.waitForSelector(".leaflet-tile-loaded", { timeout: 8_000 }).catch(() => {});
  }
  await page.waitForLoadState("networkidle").catch(() => {});

  // The admin layout falls back to its login form when the backend is down or the token is wrong.
  if (route.needs.includes("admin") && (await page.$("#admintoken"))) {
    throw new Error("admin login form shown: is the backend on :8000 running and ADMIN_TOKEN correct?");
  }

  // Freeze motion so sheets are not captured mid-animation. This sheet is excluded from the output.
  await page.addStyleTag({ content: "*,*::before,*::after{animation:none!important;transition:none!important}" })
    .then((h) => h.evaluate((el, id) => { el.id = id; }, FREEZE_ID));
  await page.waitForTimeout(50);

  const { html, css } = await page.evaluate((freezeId) => {
    const parts = [];
    for (const sheet of document.styleSheets) {
      if (sheet.ownerNode && sheet.ownerNode.id === freezeId) continue;
      try { parts.push([...sheet.cssRules].map((r) => r.cssText).join("\n")); } catch { /* cross-origin sheet */ }
    }
    document.getElementById(freezeId)?.remove();
    document.querySelectorAll("nextjs-portal").forEach((n) => n.remove());
    return { html: document.documentElement.outerHTML, css: parts.join("\n") };
  }, FREEZE_ID);

  return clean({ html, css, theme, title: `${route.title} · snapshot`, route: path, baseUrl: BASE, secrets: ctx.secrets });
}

function indexHtml(results, theme) {
  const rows = results.map((r) => {
    const status = r.status === "ok"
      ? `<a class="font-semibold text-red underline" href="${r.name}.html">${r.name}.html</a>`
      : `<span class="text-ink-3">${r.status === "skipped" ? "ข้าม" : "ไม่สำเร็จ"}: ${r.reason}</span>`;
    return `<li class="border-b border-rule py-3"><p class="font-semibold">${r.title}</p><p class="text-[0.85rem] text-ink-3">${r.route}</p><p class="mt-1">${status}</p></li>`;
  }).join("\n");
  return clean({
    html: `<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>snapshots</title></head>
<body class="bg-paper text-ink font-sans"><main class="mx-auto max-w-[640px] px-4 py-6">
<h1 class="text-[1.6rem] font-bold">ภาพหน้าจอ HTML ของปฏิทินเมือง</h1>
<p class="mt-1 text-ink-2">สร้างเมื่อ ${new Date().toLocaleString("th-TH", { timeZone: "Asia/Bangkok" })} จากแอปที่รันอยู่ แก้ไฟล์ได้เลย</p>
<ul class="mt-4">${rows}</ul></main></body></html>`,
    css: "",
    theme,
    title: "ภาพหน้าจอ HTML · ปฏิทินเมือง",
  });
}

async function main() {
  const ctx = loadContext();
  const theme = themeFromGlobals(readFileSync(resolve(REPO_ROOT, "frontend/app/globals.css"), "utf8"));
  const only = process.env.SNAPSHOT_ONLY?.split(",").map((s) => s.trim()).filter(Boolean);
  const routes = only ? ROUTES.filter((r) => only.includes(r.name)) : ROUTES;
  mkdirSync(OUT_DIR, { recursive: true });

  const browser = await chromium.launch();
  const results = [];
  try {
    for (const route of routes) {
      const gaps = unmet(route, ctx);
      const label = { name: route.name, title: route.title };
      if (gaps.length) {
        const reason = `needs ${[...new Set(gaps.map((g) => NEED_HINT[g]))].join(", ")}`;
        results.push({ ...label, route: route.path.length ? "(dynamic)" : route.path(ctx), status: "skipped", reason });
        console.log(`- ${route.name}: skipped (${reason})`);
        continue;
      }
      const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, locale: "th-TH", timezoneId: "Asia/Bangkok" });
      await context.addInitScript(seedStorage, {
        admin: ctx.adminToken || null,
        households: ctx.household ? JSON.stringify({ [ctx.household.id]: { token: ctx.household.token, name: ctx.household.name } }) : null,
        active: ctx.household?.id ?? null,
      });
      const page = await context.newPage();
      const path = route.path(ctx);
      try {
        const html = await capture(page, route, ctx, theme);
        writeFileSync(resolve(OUT_DIR, `${route.name}.html`), html);
        results.push({ ...label, route: path, status: "ok" });
        console.log(`✓ ${route.name}: ${path}`);
      } catch (e) {
        const reason = scrub(String(e?.message ?? e).split("\n")[0], ctx.secrets);
        results.push({ ...label, route: path, status: "failed", reason });
        console.log(`✗ ${route.name}: ${path} (${reason})`);
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }

  writeFileSync(resolve(OUT_DIR, "index.html"), indexHtml(results, theme));
  const ok = results.filter((r) => r.status === "ok").length;
  console.log(`\n${ok}/${results.length} screens written to design/snapshots/ (open index.html)`);
  if (ctx.missing.length) console.log(`To capture every screen, first create: ${ctx.missing.join("; ")}`);
  if (ok < results.length) process.exitCode = 1;
}

main().catch((e) => {
  console.error(`snapshot failed: ${String(e?.message ?? e).split("\n")[0]}`);
  console.error("Is the dev server running? (cd frontend && npm run dev, backend on :8000)");
  process.exitCode = 1;
});
