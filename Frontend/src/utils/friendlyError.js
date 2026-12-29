/**
 * Masks low-level technical exceptions (JSON parser errors, HTTP stack errors,
 * DevTools/Chrome internals) into calm, user-friendly status messages.
 */
const TECHNICAL_PATTERNS = [
  /json/i,
  /expecting\s*['",]/i,
  /line\s+\d+\s+column\s+\d+/i,
  /traceback/i,
  /axios/i,
  /status code\s+\d+/i,
  /planner returned/i,
  /undefined|null is not/i,
  /syntaxerror|typeerror|referenceerror/i,
];

export function toFriendlyMessage(
  raw,
  fallback = "Could not complete this step right now. Please try again."
) {
  if (!raw) return fallback;
  const text = String(raw).trim();
  if (!text) return fallback;
  if (TECHNICAL_PATTERNS.some((re) => re.test(text))) {
    return fallback;
  }
  return text;
}
