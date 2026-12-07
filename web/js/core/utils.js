/* readpaper · small helpers */
export function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

export function authorLine(paper) {
  const authors = (paper.authors || []).join(", ");
  const at = authors.indexOf("@");
  return at > 0 ? authors.slice(0, Math.max(0, at - 2)) : authors;
}

export function debounce(fn, ms) {
  let t = null;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

export function clamp(n, min, max) {
  return Math.max(min, Math.min(max, n));
}
