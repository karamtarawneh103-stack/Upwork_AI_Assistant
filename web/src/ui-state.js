export const TOAST_LEVELS = Object.freeze(["success", "warning", "error", "info"]);
export function createToast(level, message, id = "toast") { return { id, level: TOAST_LEVELS.includes(level) ? level : "info", message: String(message ?? "") }; }
export function appendToast(stack, toast, limit = 6) { return [toast, ...(Array.isArray(stack) ? stack : [])].slice(0, Math.max(1, limit)); }
