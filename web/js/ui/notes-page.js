/* readpaper · notes index page */
import { state, emit, on, labelsFor } from "../core/store.js";
import { escapeHtml } from "../core/utils.js";

const $ = (s) => document.querySelector(s);

export function render() {
  const rows = state.papers.filter((p) => p.has_summary);
  const list = $("#notesList");
  list.innerHTML = "";
  rows.forEach((p, i) => {
    const el = document.createElement("article");
    el.className = "note-row";
    el.innerHTML = `
      <span class="n-idx">${String(i + 1).padStart(2, "0")}</span>
      <div><h3>${escapeHtml(p.title_zh || p.title)}</h3><p>${escapeHtml(labelsFor(p))} · ${escapeHtml(p.date)}</p></div>
      <div class="n-meta">${p.summary_chars || 0} 字符<br>继续阅读 →</div>`;
    el.addEventListener("click", () => emit("open", { id: p.id, mode: "notes" }));
    list.appendChild(el);
  });
  $("#notesEmpty").hidden = rows.length > 0;
}

export function init() {
  on("render", render);
  on("notes:saved", render);
}
