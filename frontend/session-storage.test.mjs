import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("./src/lib/api.ts", import.meta.url), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText;
const api = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`);

function storage() {
  const data = new Map();
  return {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
    removeItem: (key) => data.delete(key),
  };
}

function session(id) {
  return {
    user_id: id, email: `${id}@example.com`, full_name: id, role: "teacher",
    must_change_password: false, access_token: `token-${id}`,
  };
}

test("each tab keeps its own login and Authorization header after refresh or logout", async () => {
  const sharedLocalStorage = storage();
  const firstTab = storage();
  const secondTab = storage();
  const headers = [];
  globalThis.fetch = async (_url, options) => {
    headers.push(options.headers.get("Authorization"));
    return { ok: true, status: 200, json: async () => ({}) };
  };

  globalThis.window = { localStorage: sharedLocalStorage, sessionStorage: firstTab };
  api.setStoredSession(session("first"));
  await api.apiRequest("/documents");

  globalThis.window = { localStorage: sharedLocalStorage, sessionStorage: secondTab };
  assert.equal(api.getStoredSession(), null);
  api.setStoredSession(session("second"));
  await api.apiRequest("/documents");

  globalThis.window = { localStorage: sharedLocalStorage, sessionStorage: firstTab };
  assert.equal(api.getStoredSession()?.user_id, "first");
  await api.apiRequest("/documents");

  globalThis.window = { localStorage: sharedLocalStorage, sessionStorage: secondTab };
  api.setStoredSession(null);
  globalThis.window = { localStorage: sharedLocalStorage, sessionStorage: firstTab };
  assert.equal(api.getStoredSession()?.user_id, "first");
  assert.deepEqual(headers, ["Bearer token-first", "Bearer token-second", "Bearer token-first"]);

  sharedLocalStorage.setItem("do_an_tn_session", JSON.stringify(session("legacy")));
  globalThis.window = { localStorage: sharedLocalStorage, sessionStorage: storage() };
  assert.equal(api.getStoredSession(), null);
  assert.equal(sharedLocalStorage.getItem("do_an_tn_session"), null);
});
