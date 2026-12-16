import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { TOAST_LEVELS, createToast, appendToast } from "./ui-state.js";
test("four toast levels are supported", () => { assert.deepEqual(TOAST_LEVELS, ["success","warning","error","info"]); for (const level of TOAST_LEVELS) assert.equal(createToast(level,"x").level,level); });
test("unknown toast levels fall back to info", () => assert.equal(createToast("fatal","x").level,"info"));
test("stack caps size and prepends newest", () => { const old=[1,2,3].map(n=>createToast("info",String(n),String(n))); assert.deepEqual(appendToast(old,createToast("success","new","new"),3).map(x=>x.id),["new","1","2"]); });

test("main UI wires the owner-scoped CRUD actions", () => {
  const source = readFileSync(new URL("./main.jsx", import.meta.url), "utf8");
  for (const marker of [
    'method: "PATCH"', 'method: "DELETE"',
    'editTask(task)', 'deleteTask(task.project_id, task.id)',
    'copyProposalAsDraft(proposal)', 'deleteProposal(proposal)',
    'deleteSavedUpworkJob(item)', 'editSavedSearch(item)',
    'editClient(client)', 'deleteClient(client)',
    'editClientMessage(message)', 'deleteClientMessage(message)',
    '/api/v1/clients/', '/api/v1/saved-searches/'
  ]) assert.ok(source.includes(marker), `missing UI CRUD wiring: ${marker}`);
});

test("Obsidian theme, grouped navigation and theme switch are present", () => {
  const source = readFileSync(new URL("./main.jsx", import.meta.url), "utf8");
  assert.ok(source.includes('localStorage.getItem("upwork-ai.theme")'));
  assert.ok(source.includes('setTheme((current) => current === "dark" ? "light" : "dark")'));
  assert.equal((source.match(/nav-group-title/g) || []).length, 3);
  assert.ok(source.includes('className="theme-toggle"'));
});
