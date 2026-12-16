import test from "node:test";
import assert from "node:assert/strict";
import { formatPostedDate, getUpworkPublishedAt } from "./published-date.js";

test("database created_at and synchronization timestamps are never publication dates", () => {
  const item = {
    created_at: "2026-12-16T09:00:00Z",
    created_on: "2026-12-16T09:00:00Z",
    fetched_at: "2026-12-16T09:05:00Z",
    last_synced_at: "2026-12-16T09:05:00Z"
  };
  assert.equal(getUpworkPublishedAt(item), null);
  assert.deepEqual(formatPostedDate(getUpworkPublishedAt(item)), {
    relative: "تاريخ النشر غير متوفر", local: ""
  });
});

test("publication timestamp is read from the canonical field or original source payload", () => {
  assert.equal(getUpworkPublishedAt({ published_at: "2026-12-15T10:00:00Z" }), "2026-12-15T10:00:00Z");
  assert.equal(getUpworkPublishedAt({
    created_at: "2026-12-16T09:00:00Z",
    source_payload: { publishedDateTime: "2026-12-15T10:00:00Z" }
  }), "2026-12-15T10:00:00Z");
  assert.equal(getUpworkPublishedAt({
    source_payload: { data: { marketplaceJobPosting: { publishedOn: "2026-12-15T10:00:00Z" } } }
  }), "2026-12-15T10:00:00Z");
});

test("Upwork createdDateTime is accepted as a source publication field", () => {
  assert.equal(getUpworkPublishedAt({ createdDateTime: "2026-12-15T10:00:00Z" }), "2026-12-15T10:00:00Z");
});

test("local display includes an absolute browser-local date and time", () => {
  const formatted = formatPostedDate("2026-12-15T10:00:00Z", "en-GB");
  assert.ok(formatted.relative);
  assert.ok(formatted.local);
});
