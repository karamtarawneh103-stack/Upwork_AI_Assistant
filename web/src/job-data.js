// Canonical job-data helpers. Keep full-description handling centralized and covered by tests.
function sanitizeJobText(value) {
  return String(value || "")
    .replace(/<\/?untrusted_participant_content\s*>/gi, "")
    .replace(/&lt;\/?untrusted_participant_content\s*&gt;/gi, "")
    .replace(/&#x?0*20;|&nbsp;/gi, " ")
    .replace(/^[\s\\]+|[\s\\]+$/g, "")
    .trim();
}

export function getJobDescription(item) {
  // Only source fields known to contain the actual job body are accepted.
  // Search snippets/previews are intentionally excluded.
  const candidates = [
    item?.description_clean, item?.full_description, item?.description, item?.description_text,
    item?.content?.description, item?.job_description,
    item?.original_payload?.full_description, item?.original_payload?.description,
    item?.original_payload?.description_text, item?.original_payload?.job_description,
    item?.original_payload?.content?.description,
    item?.original_payload?.details?.full_description, item?.original_payload?.details?.description,
    item?.original_payload?.details?.content?.description,
    item?.original_payload?.data?.marketplaceJobPosting?.content?.description,
    item?.details?.full_description, item?.details?.description,
    item?.details?.content?.description,
    item?.job?.full_description, item?.job?.description,
    item?.job?.content?.description,
    item?.data?.marketplaceJobPosting?.content?.description,
    item?.result_payload?.data?.marketplaceJobPosting?.content?.description
  ];
  const raw = candidates.find((value) => typeof value === "string" && value.trim()) || "";
  return sanitizeJobText(raw);
}

export function mergeJobPayload(previous, incoming) {
  if (!previous || typeof previous !== "object" || Array.isArray(previous)) return incoming || {};
  if (!incoming || typeof incoming !== "object" || Array.isArray(incoming)) return previous;
  const merged = { ...previous };
  for (const [key, value] of Object.entries(incoming)) {
    // Missing values from a partial search response must not erase captured details.
    if (value === null || value === undefined || value === "") continue;
    merged[key] = value && typeof value === "object" && !Array.isArray(value)
      ? mergeJobPayload(previous[key], value)
      : value;
  }
  return merged;
}
