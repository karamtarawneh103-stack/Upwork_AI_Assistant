import test from "node:test";
import assert from "node:assert/strict";
import { getJobDescription, mergeJobPayload } from "./job-data.js";

test("reads the full description from supported Upwork response shapes", () => {
  const full = "Build and maintain the customer portal.";
  assert.equal(getJobDescription({ data: { marketplaceJobPosting: { content: { description: full } } } }), full);
  assert.equal(getJobDescription({ original_payload: { details: { description: full } } }), full);
  assert.equal(getJobDescription({ original_payload: { data: { marketplaceJobPosting: { content: { description: full } } } } }), full);
});

test("never treats search snippets as the original job description", () => {
  assert.equal(getJobDescription({ description_snippet: "Short preview" }), "");
  assert.equal(getJobDescription({ snippet: "Short preview", summary: "Generated summary" }), "");
});

test("sanitizes wrapper markers without changing the description content", () => {
  assert.equal(getJobDescription({ description: "<untrusted_participant_content>Real job text</untrusted_participant_content>" }), "Real job text");
});

test("merges partial refreshes without erasing a previously captured full description", () => {
  const previous = { description: "Full source text", details: { description: "Nested full text", url: "https://upwork.com/jobs/1" } };
  const incoming = { description: null, details: { description: "", status: "refreshed" }, title: "Updated title" };
  assert.deepEqual(mergeJobPayload(previous, incoming), {
    description: "Full source text",
    details: { description: "Nested full text", url: "https://upwork.com/jobs/1", status: "refreshed" },
    title: "Updated title"
  });
});

test("does not replace a useful previous payload with an absent response", () => {
  const previous = { description: "Full text" };
  assert.deepEqual(mergeJobPayload(previous, null), previous);
});
