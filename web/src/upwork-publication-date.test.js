import test from "node:test";
import assert from "node:assert/strict";
import { formatUpworkPublishedAt, getUpworkPublishedAt } from "./upwork-publication-date.js";

test("database creation and sync timestamps are never used as posting dates", () => {
  const job = {
    created_at: "2026-12-16T09:00:00Z",
    last_synced_at: "2026-12-16T09:05:00Z"
  };
  assert.equal(getUpworkPublishedAt(job), null);
  assert.equal(formatUpworkPublishedAt(null).relative, "تاريخ النشر غير متوفر");
});

test("reads canonical published_at or explicit fields from the original Upwork payload", () => {
  assert.equal(getUpworkPublishedAt({ published_at: "2026-12-15T10:00:00Z" }), "2026-12-15T10:00:00Z");
  assert.equal(getUpworkPublishedAt({ source_payload: { publishedDateTime: "2026-12-15T10:00:00Z" } }), "2026-12-15T10:00:00Z");
  assert.equal(getUpworkPublishedAt({ source_payload: { publishedOn: "2026-12-15T10:00:00Z" } }), "2026-12-15T10:00:00Z");
  assert.equal(getUpworkPublishedAt({ source_payload: { createdOn: "2026-12-15T10:00:00Z" } }), "2026-12-15T10:00:00Z");
  assert.equal(getUpworkPublishedAt({ source_payload: { data: { marketplaceJobPosting: { publishedOn: "2026-12-15T10:00:00Z" } } } }), "2026-12-15T10:00:00Z");
});

test("formats the timestamp in the browser's local timezone", () => {
  const formatted = formatUpworkPublishedAt("2026-12-15T10:00:00Z");
  assert.ok(formatted.relative);
  assert.ok(formatted.local);
});
