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


test("interested-opportunity decisions use the saved-list table and owner scope", () => {
  const source = readFileSync(new URL("./main.jsx", import.meta.url), "utf8");
  assert.ok(source.includes('onClick={() => saveLiveOpportunityDecision(item, "interested")}'));
  assert.ok(source.includes('.from("opportunity_decisions")'));
  assert.ok(source.includes('.eq("user_id", session.user.id)'));
  assert.ok(source.includes('{ onConflict: "user_id,external_job_id" }'));
  assert.ok(source.includes('pushToast("error", message)'));
  assert.ok(source.includes('method: "PATCH", body: JSON.stringify({ user_status: status })'));
});

test("sidebar counters remain connected to their live collection state", () => {
  const source = readFileSync(new URL("./main.jsx", import.meta.url), "utf8");
  for (const marker of [
    "{savedOpportunities.length}", "{savedSearches.length}", "{localOpportunities.length}",
    "{proposals.length}", "{projects.length}", "{clients.length}",
    "projects.reduce((n,p) => n + (projectTasks[p.id] || []).length, 0)"
  ]) assert.ok(source.includes(marker), "missing live sidebar count: " + marker);
});

test("RTL job cards, details labels, four-column filters and workflow have layout rules", () => {
  const styles = readFileSync(new URL("./styles.css", import.meta.url), "utf8");
  for (const marker of [
    "grid-template-columns: repeat(4, minmax(0, 1fr))",
    ".agent-job-details[open] .agent-job-expand-hint .when-closed",
    ".agent-job-details[open] .agent-job-expand-hint .when-open",
    ".agent-job-summary", "direction: rtl", ".save-search-form", ".compact-workflow",
    ".notification-bell svg"
  ]) assert.ok(styles.includes(marker), "missing visual regression rule: " + marker);
});

test("page-scoped visibility preserves the workflow flex layout", () => {
  const styles = readFileSync(new URL("./styles.css", import.meta.url), "utf8");
  assert.ok(styles.includes('.main-content[data-page="opportunities"] > .compact-workflow { display: flex; }'));
  assert.ok(styles.includes(".saved-opportunity-card"));
});


test("ignored opportunity decisions can be deleted through the owner-scoped API", () => {
  const source = readFileSync(new URL("./main.jsx", import.meta.url), "utf8");
  assert.ok(source.includes("async function deleteOpportunityDecision(item)"));
  assert.ok(source.includes('"/api/v1/opportunity-decisions/" + encodeURIComponent(externalJobId)'));
  assert.ok(source.includes('method: "DELETE"'));
  assert.ok(source.includes('window.confirm("هل تريد حذف قرار تجاهل هذه الوظيفة نهائياً من قائمتك؟")'));
  assert.ok(source.includes('setIgnoredOpportunities((current) => current.filter((row) => row.external_job_id !== externalJobId))'));
  assert.ok(source.includes('className="danger-button" onClick={() => deleteOpportunityDecision(item)}>حذف</button>'));
});

test("toast stack is anchored to the lower left", () => {
  const styles = readFileSync(new URL("./styles.css", import.meta.url), "utf8");
  assert.ok(styles.includes(".toast-stack { position: fixed; z-index: 60; bottom: 20px; left: 20px; top: auto;"));
});
