/* readpaper · app router and bootstrap */
import * as api from "./core/api.js";
import { state, emit, on } from "./core/store.js";
import { applyAppearance } from "./core/appearance.js";
import * as home from "./ui/home.js";
import * as libraryPage from "./ui/library-page.js";
import * as notesPage from "./ui/notes-page.js";
import * as settingsPage from "./ui/settings-page.js";
import * as reader from "./ui/reader.js";
import * as assistant from "./ui/assistant.js";
import * as notes from "./ui/notes.js";

const $ = (s) => document.querySelector(s);
const PAGES = { home: "homePage", library: "libraryPage", settings: "settingsPage", notes: "notesPage", reader: "readerPage" };

function setRouteClass(route) {
  document.body.className = document.body.className
    .split(" ")
    .filter((c) => !c.startsWith("route-"))
    .join(" ")
    .trim();
  document.body.classList.add("route-" + route);
  state.route = route;
}

function currentSection() {
  const active = document.querySelector("#settingsNav button.active");
  return active ? active.dataset.section : "llm";
}

function navigate(target, options = {}) {
  const route = typeof target === "string" ? target : target.route;
  const opts = typeof target === "string" ? options : target;
  if (route !== "reader") {
    if (state.aiOpen) assistant.close();
    if (state.immersive) reader.setImmersive(false);
  }
  setRouteClass(route);
  const titles = { home: "readpaper", library: "论文库 · readpaper", settings: "设置 · readpaper", notes: "阅读笔记 · readpaper" };
  if (titles[route]) document.title = titles[route];
  Object.entries(PAGES).forEach(([key, id]) => {
    const el = $("#" + id);
    if (el) el.hidden = key !== route;
  });
  document.querySelectorAll("#navLinks button").forEach((b) => b.classList.toggle("active", b.dataset.nav === route));
  if (route === "home") home.render();
  else if (route === "library") libraryPage.render();
  else if (route === "notes") notesPage.render();
  else if (route === "settings") settingsPage.render(opts.section || currentSection());
  else if (route === "reader") {
    if (!state.currentId) state.currentId = state.papers[0]?.id || null;
    reader.render();
    if (opts.mode) reader.showMode(opts.mode);
  }
  const hash = route === "reader" ? `#/read/${state.currentId || ""}` : route === "settings" ? `#/settings/${opts.section || "llm"}` : `#/${route}`;
  history.replaceState(null, "", hash);
}

function selectPaper(id, mode) {
  const paper = state.papers.find((p) => p.id === id);
  if (!paper) return;
  const wasReader = state.route === "reader";
  state.currentId = id;
  localStorage.setItem("rp-last", id);
  document.title = `${(paper.title_zh || paper.title).slice(0, 54)} · readpaper`;
  if (state.route !== "reader") navigate("reader");
  else reader.render();
  if (mode) reader.showMode(mode);
  else if (!wasReader) reader.showMode("pdf");
  notes.load(id);
  assistant.setContext();
  assistant.loadFor(id);
  emit("paper:selected", id);
}

function initialRoute() {
  const h = location.hash;
  if (h.startsWith("#/read/")) {
    const id = h.slice(7);
    if (state.papers.some((p) => p.id === id)) return { route: "reader", id };
  }
  if (h.startsWith("#/settings/")) return { route: "settings", section: h.slice(11) };
  if (h === "#/library") return { route: "library" };
  if (h === "#/notes") return { route: "notes" };
  if (h && h.startsWith("#") && state.papers.some((p) => p.id === h.slice(1))) return { route: "reader", id: h.slice(1) };
  return { route: "home" };
}

function bindTopbar() {
  $("#homeBtn").addEventListener("click", () => navigate("home"));
  $("#logoBtn").addEventListener("click", () => navigate("home"));
  document.querySelectorAll("#navLinks button").forEach((b) => {
    b.addEventListener("click", () => navigate(b.dataset.nav));
  });
  $("#themeBtn").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("rp-theme-zhihu", next);
  });
  $("#settingsQuickBtn").addEventListener("click", () => navigate("settings", { section: "llm" }));
}

function bindKeys() {
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (state.aiOpen) return assistant.close();
      if (state.immersive) return reader.setImmersive(false);
      return;
    }
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)
      || document.activeElement?.isContentEditable;
    if (typing) return;
    if (e.key === "h" || e.key === "H") { e.preventDefault(); navigate("home"); }
    else if (e.key === "l" || e.key === "L") { e.preventDefault(); navigate("library"); }
    else if (e.key === "s" || e.key === "S") { e.preventDefault(); navigate("settings"); }
    else if (e.key === "n" || e.key === "N") { e.preventDefault(); navigate("notes"); }
    else if (e.key === "a" || e.key === "A" || e.key === "c" || e.key === "C") {
      if (state.route === "reader") { e.preventDefault(); assistant.toggle(); }
    } else if (e.key === "f" || e.key === "F") {
      if (state.route === "reader") { e.preventDefault(); reader.setImmersive(!state.immersive); }
    } else if (e.key === "/") {
      e.preventDefault();
      navigate("library");
      setTimeout(() => $("#libSearch").focus(), 80);
    } else if (e.altKey && e.key === "ArrowLeft" && state.route === "reader") {
      e.preventDefault(); reader.step(-1);
    } else if (e.altKey && e.key === "ArrowRight" && state.route === "reader") {
      e.preventDefault(); reader.step(1);
    }
  });
}

async function boot() {
  const savedTheme = localStorage.getItem("rp-theme-zhihu");
  if (savedTheme) document.documentElement.dataset.theme = savedTheme;

  let papersData;
  let topicsData;
  let cfg;
  try {
    [papersData, topicsData, cfg] = await Promise.all([api.getPapers(), api.getTopics(), api.getConfig()]);
  } catch (err) {
    $("#homePage").innerHTML = `<div class="page-wrap"><h1>readpaper</h1><p>无法加载数据：${err.message}</p><p>请确认 python server.py 正在运行。</p></div>`;
    return;
  }
  state.papers = papersData.papers || [];
  state.directions = topicsData.directions || [];
  state.config = cfg;
  applyAppearance(cfg);

  home.init();
  libraryPage.init();
  notesPage.init();
  settingsPage.init();
  reader.init();
  assistant.init();
  notes.init();
  bindTopbar();
  bindKeys();

  on("navigate", (target) => navigate(target));
  on("select", (id) => selectPaper(id));
  on("open", ({ id, mode }) => selectPaper(id, mode));
  on("notes:saved", () => {
    home.render();
    libraryPage.render();
    notesPage.render();
  });
  on("topics:changed", () => {
    home.render();
    libraryPage.render();
    reader.render();
  });

  const start = initialRoute();
  if (start.route === "reader") selectPaper(start.id);
  else if (start.route === "settings") navigate("settings", { section: start.section });
  else navigate(start.route);
  if (!state.currentId) {
    const remembered = localStorage.getItem("rp-last");
    state.currentId = state.papers.find((p) => p.id === remembered)?.id || state.papers[0]?.id || null;
    assistant.setContext();
  }
}

boot();
