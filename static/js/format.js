/**
 * Pure formatting, HTML escaping, and telemetry metric parsing utilities.
 */

export function parseMetricNumber(val) {
  if (typeof val === "number" && Number.isFinite(val)) return val;
  const s = String(val || "").replace(/,/g, "").trim();
  if (!s) return 0;
  // Reject clock/duration strings (e.g. "05:42", "5m 30s", "12min", "45s") so "m" never multiplies by 1e6
  if (
    /\d\s*:\s*\d/.test(s) ||
    /\d\s*[hHdD]\s*\d/.test(s) ||
    /\d\s*m\s*\d+\s*s\b/i.test(s) ||
    /\b\d+\s*(?:min|mins|sec|secs|hr|hrs|hour|hours)\b/i.test(s) ||
    /^\d+\s*[ms]$/.test(s)
  ) {
    return 0;
  }
  const m = s.match(/(-?\d+(?:\.\d+)?)\s*(?:([kmbqtKMBQT])(?![a-zA-Z0-9]))?/);
  if (!m) return 0;
  let n = parseFloat(m[1]);
  if (!Number.isFinite(n)) return 0;
  const suf = (m[2] || "").toLowerCase();
  if (suf === "k") n *= 1e3;
  else if (suf === "m") n *= 1e6;
  else if (suf === "b") n *= 1e9;
  else if (suf === "t") n *= 1e12;
  else if (suf === "q") n *= 1e15;
  return n;
}

export function parseLabeledMetric(raw) {
  const s = String(raw || "").trim();
  if (!s || s === "-" || /^waiting/i.test(s) || /^joined/i.test(s) || /^loading/i.test(s)) return null;
  const idx = s.indexOf(":");
  if (idx > 0 && idx < 28) {
    const label = s.slice(0, idx).trim();
    const valStr = s.slice(idx + 1).trim();
    const num = parseMetricNumber(valStr);
    return { label, rawVal: valStr, num, hasNum: /\d/.test(valStr) };
  }
  const num = parseMetricNumber(s);
  return { label: "Metric", rawVal: s, num, hasNum: /\d/.test(s) };
}

export function fmtExpiry(ts) {
  if (!ts) return "No expiry";
  const diff = ts - Date.now() / 1000;
  if (diff <= 0) return "Expired";
  const days = Math.floor(diff / 86400);
  const hrs = Math.floor((diff % 86400) / 3600);
  if (days > 0) return `${days}d ${hrs}h left`;
  return `${Math.max(1, hrs)}h left`;
}

export function fmtNum(n) {
  const v = Number(n || 0);
  if (!Number.isFinite(v)) return "0";
  return Math.round(v).toLocaleString("en-US");
}

export function fmtCompact(n) {
  const v = Number(n || 0);
  if (!Number.isFinite(v)) return "0";
  if (Math.abs(v) >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M`;
  if (Math.abs(v) >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return String(Math.round(v));
}

export function initialsOf(name) {
  const words = String(name || "?").trim().split(/\s+/);
  return words
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");
}

export function fmtUptime(sec) {
  if (!sec || sec <= 0) return "-";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return `${h}j ${m}m`;
  if (m > 0) return `${m}m ${s}d`;
  return `${s}d`;
}

export function escHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function fmtBytes(b) {
  const n = Number(b || 0);
  if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(2)} GB`;
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)} MB`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)} KB`;
  return `${n} B`;
}
