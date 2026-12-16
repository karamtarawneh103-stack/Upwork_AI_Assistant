const PUBLISHED_FIELDS = [
  "published_at", "publishedAt", "published_date", "publishedDate",
  "publishedDateTime", "publishedOn", "createdDateTime", "createdOn",
  "posted_at", "postedAt", "datePublished", "publicationDate",
  "marketplaceJobPosting.publishedDateTime", "marketplaceJobPosting.publishedOn",
  "data.marketplaceJobPosting.publishedDateTime", "data.marketplaceJobPosting.publishedOn",
  "jobPosting.publishedDateTime", "jobPosting.publishedOn",
  "data.jobPosting.publishedDateTime", "data.jobPosting.publishedOn"
];

function readPath(value, path) {
  return path.split(".").reduce((current, key) =>
    current && typeof current === "object" ? current[key] : undefined, value);
}

export function getUpworkPublishedAt(item) {
  if (!item || typeof item !== "object") return null;
  const sourcePayload = item.source_payload && typeof item.source_payload === "object"
    ? item.source_payload : null;
  for (const source of [item, sourcePayload]) {
    if (!source) continue;
    for (const field of PUBLISHED_FIELDS) {
      const value = readPath(source, field);
      if ((typeof value === "string" || typeof value === "number") && value !== "") return value;
    }
  }
  // Intentionally do not fall back to created_at, created_on, fetched_at,
  // last_synced_at, or any database synchronization timestamp.
  return null;
}

export function formatPostedDate(value, locale = "ar") {
  if (value === null || value === undefined || value === "") {
    return { relative: "تاريخ النشر غير متوفر", local: "" };
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return { relative: "تاريخ النشر غير متوفر", local: "" };
  }
  const seconds = Math.round((date.getTime() - Date.now()) / 1000);
  const abs = Math.abs(seconds);
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  let relative;
  if (abs < 60) relative = rtf.format(Math.round(seconds), "second");
  else if (abs < 3600) relative = rtf.format(Math.round(seconds / 60), "minute");
  else if (abs < 86400) relative = rtf.format(Math.round(seconds / 3600), "hour");
  else if (abs < 604800) relative = rtf.format(Math.round(seconds / 86400), "day");
  else relative = date.toLocaleDateString(locale, { year: "numeric", month: "short", day: "numeric" });
  return {
    relative,
    // Date is parsed as an absolute instant and rendered in the browser's local timezone.
    local: date.toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" })
  };
}
