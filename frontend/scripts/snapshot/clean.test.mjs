import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { clean, MASK, TAILWIND_CDN, themeFromGlobals } from "./clean.mjs";
import { loadContext } from "./context.mjs";
import { ROUTES, unmet } from "./routes.mjs";

const PAGE = `<html lang="th" class="__variable_a1 h-full antialiased"><head>
<meta charset="utf-8"><title>x</title>
<link rel="preload" href="/_next/static/media/font.woff2" as="font">
<link rel="stylesheet" href="/_next/static/css/app.css">
<script src="/_next/static/chunks/main.js"></script>
<script>self.__next_f=[]</script>
<style>.old{color:red}</style>
</head><body class="min-h-full"><main class="flex-1 px-4 pt-5 pb-28"><h1>วันนี้</h1></main>
<nextjs-portal><div>dev overlay</div></nextjs-portal></body></html>`;

const CSS = `.bg-red{background-color:var(--red)}
@font-face{font-family:"__Anuphan_x";src:url(/_next/static/media/a.woff2) format("woff2")}
.leaflet-control-layers-toggle{background-image:url("/_next/static/media/layers.png")}`;

test("clean: removes scripts, links and dev overlay; inlines CSS; keeps classes", () => {
  const out = clean({ html: PAGE, css: CSS, baseUrl: "http://localhost:3000" });
  assert.ok(!out.includes("/_next/static/chunks/main.js"));
  assert.ok(!out.includes("__next_f"));
  assert.ok(!out.includes("nextjs-portal"));
  assert.ok(!out.includes('href="/_next/static/css/app.css"'));
  assert.ok(!out.includes(".old{color:red}"));
  assert.ok(out.includes(".bg-red{background-color:var(--red)}"));
  assert.ok(out.includes('<main class="flex-1 px-4 pt-5 pb-28">'));
  assert.ok(out.includes('class="__variable_a1 h-full antialiased"'));
  assert.ok(out.includes('<body class="min-h-full">'));
  assert.ok(out.startsWith("<!DOCTYPE html>"));
});

test("clean: drops Next font-face rules and absolutizes CSS urls", () => {
  const out = clean({ html: PAGE, css: CSS, baseUrl: "http://localhost:3000" });
  assert.ok(!out.includes("__Anuphan_x"));
  assert.ok(out.includes('url("http://localhost:3000/_next/static/media/layers.png")'));
});

test("clean: adds Tailwind CDN, theme tokens and the three fonts", () => {
  const globals = `@import "tailwindcss";\n:root {\n  --red: #d21f26;\n}\n@theme inline {\n  --color-red: var(--red);\n}\nbody { color: red; }`;
  const theme = themeFromGlobals(globals);
  assert.ok(theme.includes("--red: #d21f26"));
  assert.ok(!theme.includes("body"));
  const out = clean({ html: PAGE, css: CSS, theme });
  assert.ok(out.includes(`<script src="${TAILWIND_CDN}"></script>`));
  assert.ok(out.includes('<style type="text/tailwindcss">'));
  assert.ok(out.includes("--color-red: var(--red)"));
  for (const f of ["Anuphan", "Sarabun", "Barlow+Condensed", '"Barlow Condensed"']) assert.ok(out.includes(f), f);
});

test("clean: real globals.css yields the app tokens", async () => {
  const { readFileSync } = await import("node:fs");
  const theme = themeFromGlobals(readFileSync(new URL("../../app/globals.css", import.meta.url), "utf8"));
  for (const t of ["--color-red", "--color-ai-wash", "--color-ink-3", "--paper:"]) assert.ok(theme.includes(t), t);
});

test("clean: scrubs secrets in raw and URL-encoded form", () => {
  const token = "tok_A+b/c=secret123";
  const html = PAGE.replace("<h1>วันนี้</h1>", `<a href="/api/ics/x.ics?token=${encodeURIComponent(token)}">ics</a><p>${token}</p>`);
  const out = clean({ html, css: CSS, secrets: [token, ""] });
  assert.ok(!out.includes(token));
  assert.ok(!out.includes(encodeURIComponent(token)));
  assert.ok(out.includes(MASK));
});

test("context: reads newest household, notices and admin token from temp files", () => {
  const dir = mkdtempSync(join(tmpdir(), "snap-"));
  try {
    const dbPath = join(dir, "t.db");
    const envPath = join(dir, ".env");
    writeFileSync(envPath, "# c\nADMIN_TOKEN='adm-secret-1'\nOTHER=1\n");
    const db = new DatabaseSync(dbPath);
    db.exec("create table households (id text primary key, body text not null); create table notices (id text primary key, created_at text not null, body text not null);");
    const hh = db.prepare("insert into households values (?, ?)");
    hh.run("h1", JSON.stringify({ name: "เก่า", ics_token: "old-token-1", created_at: "2026-11-01T00:00:00Z" }));
    hh.run("h2", JSON.stringify({ name: "ใหม่", ics_token: "new-token-2", created_at: "2026-11-30T00:00:00Z" }));
    const nn = db.prepare("insert into notices values (?, ?, ?)");
    nn.run("n1", "2026-11-29T00:00:00Z", JSON.stringify({ plans: [{ household_id: "h2" }] }));
    nn.run("n2", "2026-11-30T00:00:00Z", JSON.stringify({ plans: [] }));
    db.close();

    const ctx = loadContext({ dbPath, envPath, env: {} });
    assert.equal(ctx.adminToken, "adm-secret-1");
    assert.deepEqual(ctx.household, { id: "h2", name: "ใหม่", token: "new-token-2" });
    assert.equal(ctx.noticeId, "n2");
    assert.equal(ctx.householdNoticeId, "n1");
    assert.deepEqual(ctx.missing, []);
    assert.deepEqual(ctx.secrets, ["adm-secret-1", "new-token-2"]);

    const pinned = loadContext({ dbPath, envPath, env: { SNAPSHOT_HOUSEHOLD_ID: "h1" } });
    assert.equal(pinned.household.id, "h1");
    assert.equal(pinned.householdNoticeId, "n2");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("context: reports what is missing when there is no data", () => {
  const ctx = loadContext({ dbPath: "/nonexistent/x.db", envPath: "/nonexistent/.env", env: {} });
  assert.equal(ctx.household, null);
  assert.equal(ctx.missing.length, 3);
  assert.deepEqual(ctx.secrets, []);
});

test("routes: 8 screens with unique output names; unmet() gates on context", () => {
  assert.equal(ROUTES.length, 8);
  assert.equal(new Set(ROUTES.map((r) => r.name)).size, 8);
  const empty = { adminToken: "", household: null, noticeId: null, householdNoticeId: null };
  assert.deepEqual(ROUTES.filter((r) => unmet(r, empty).length === 0).map((r) => r.name), ["home", "household-new"]);
});
