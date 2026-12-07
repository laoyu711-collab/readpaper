/* readpaper · 论文库：每日推荐 + 顶会论文集 */
import { state, emit, on, labelsFor } from "../core/store.js";
import { escapeHtml } from "../core/utils.js";
import * as conferencePage from "./conference-page.js";

const $ = (s) => document.querySelector(s);
let view = { mode: "home", date: "" };

function dates() {
  return [...new Set(state.papers.map((p) => p.date))].sort().reverse();
}

function renderHome() {
  view.mode = "home";
  $("#libHome").hidden = false;
  $("#libDaily").hidden = true;
  $("#libConference").hidden = true;

  const datesList = dates();
  const box = $("#libDailyCards");
  box.innerHTML = "";
  datesList.forEach((d) => {
    const rows = state.papers.filter((p) => p.date === d);
    const topics = [...new Set(rows.flatMap((p) => p.topics || []))].slice(0, 3);
    const card = document.createElement("button");
    card.className = "collection-card daily-collection";
    card.innerHTML = `
      <div class="collection-top"><span>DAILY</span><span>${rows.length} 篇</span></div>
      <h3>${d.replace(/-/g, ".")}</h3>
      <p>${rows.slice(0, 2).map((p) => escapeHtml(p.title_zh || p.title)).join(" · ")}</p>
      <div class="collection-foot"><span>${topics.map((t) => escapeHtml(labelsFor({ topics: [t] }))).join(" / ") || "论文集"}</span><span class="arrow">→</span></div>`;
    card.addEventListener("click", () => openDaily(d));
    box.appendChild(card);
  });
  $("#libDailySummary").textContent = `${datesList.length} 个推荐日`;
  conferencePage.renderRoot(state.conferenceYear || 2026);
}

function renderDateChips() {
  const box = $("#libDates");
  box.innerHTML = "";
  const mk = (label, value) => {
    const b = document.createElement("button");
    b.className = "date-chip" + (state.filter === value ? " active" : "");
    b.textContent = label;
    b.addEventListener("click", () => {
      state.filter = value;
      renderDailyGrid();
    });
    return b;
  };
  box.appendChild(mk("全部", "all"));
  dates().forEach((d) => box.appendChild(mk(d.slice(5), d)));
}

function renderDailyGrid() {
  const q = state.query.trim().toLowerCase();
  const rows = state.papers.filter((p) => {
    if (state.filter !== "all" && p.date !== state.filter) return false;
    if (!q) return true;
    return [p.title, p.title_zh, p.tldr, p.arxiv_id, p.venue, labelsFor(p)]
      .join(" ").toLowerCase().includes(q);
  });
  const grid = $("#libGrid");
  grid.innerHTML = "";
  rows.forEach((p) => {
    const card = document.createElement("article");
    card.className = "book-card";
    card.innerHTML = `
      <div class="book-meta"><span class="topic">${escapeHtml(labelsFor(p))}</span><span>${escapeHtml(p.date)}</span><span class="id">${escapeHtml(p.arxiv_id || p.id)}</span></div>
      <h3>${escapeHtml(p.title_zh || p.title)}</h3>
      <p>${escapeHtml((p.affiliations || [])[0] || "—")} · ${escapeHtml(p.tldr || p.venue || "")}</p>`;
    card.addEventListener("click", () => emit("select", p.id));
    grid.appendChild(card);
  });
  $("#libCount").textContent = `${rows.length} 篇`;
}

function openDaily(date) {
  view = { mode: "daily", date };
  state.filter = date;
  $("#libHome").hidden = true;
  $("#libConference").hidden = true;
  $("#libDaily").hidden = false;
  $("#libDailyTitle").textContent = `${date.replace(/-/g, ".")} 推荐`;
  renderDateChips();
  renderDailyGrid();
}

function renderDaily() {
  $("#libHome").hidden = true;
  $("#libConference").hidden = true;
  $("#libDaily").hidden = false;
  $("#libDailyTitle").textContent = `${state.filter === "all" ? "全部日期" : state.filter.replace(/-/g, ".")} 推荐`;
  renderDateChips();
  renderDailyGrid();
}

export function render() {
  if (view.mode === "daily") renderDaily();
  else renderHome();
}

export function init() {
  $("#libSearch").addEventListener("input", (e) => {
    state.query = e.target.value;
    renderDailyGrid();
  });
  $("#libBackDaily").addEventListener("click", renderHome);
  conferencePage.init();
  on("render", render);
  on("notes:saved", render);
}
