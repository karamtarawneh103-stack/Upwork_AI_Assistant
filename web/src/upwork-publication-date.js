const SOURCE_PUBLICATION_FIELDS = ["published_at", "publishedDateTime", "publishedOn", "createdOn"];

export function getUpworkPublishedAt(job) {
  if (!job || typeof job !== "object") return null;
  if (job.published_at) return job.published_at;
  const source = job.source_payload && typeof job.source_payload === "object" ? job.source_payload : {};
  const sourceObjects = [
    source,
    source.marketplaceJobPosting,
    source.data?.marketplaceJobPosting,
    source.jobPosting,
    source.data?.jobPosting
  ];
  for (const sourceObject of sourceObjects) {
    if (!sourceObject || typeof sourceObject !== "object") continue;
    for (const field of SOURCE_PUBLICATION_FIELDS) {
      if (sourceObject[field]) return sourceObject[field];
    }
  }
  return null;
}

export function formatUpworkPublishedAt(value) {
  if (!value) return { relative: "تاريخ النشر غير متوفر", local: "" };
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return { relative: "تاريخ النشر غير متوفر", local: "" };
  const seconds = Math.round((date.getTime() - Date.now()) / 1000);
  const abs = Math.abs(seconds);
  const relativeTime = new Intl.RelativeTimeFormat("ar", { numeric: "auto" });
  const relative = abs < 60 ? relativeTime.format(Math.round(seconds), "second")
    : abs < 3600 ? relativeTime.format(Math.round(seconds / 60), "minute")
    : abs < 86400 ? relativeTime.format(Math.round(seconds / 3600), "hour")
    : abs < 604800 ? relativeTime.format(Math.round(seconds / 86400), "day")
    : date.toLocaleDateString("ar", { year: "numeric", month: "short", day: "numeric" });
  return { relative, local: date.toLocaleString("ar", { dateStyle: "medium", timeStyle: "short" }) };
}
