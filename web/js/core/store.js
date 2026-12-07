/* readpaper · shared state and event bus */
export const state = {
  papers: [],
  directions: [],
  config: null,
  route: "home",
  currentId: null,
  mode: "pdf",
  libraryOpen: false,
  aiOpen: false,
  immersive: false,
  chats: {},
  read: new Set(JSON.parse(localStorage.getItem("rp-read") || "[]")),
  filter: "all",
  query: "",
};

const EVENT_PREFIX = "rp:";

export function emit(type, detail) {
  document.dispatchEvent(new CustomEvent(EVENT_PREFIX + type, { detail }));
}

export function on(type, fn) {
  document.addEventListener(EVENT_PREFIX + type, (e) => fn(e.detail));
}

export function currentPaper() {
  return state.papers.find((p) => p.id === state.currentId) || null;
}

export function paperIndex() {
  return state.papers.findIndex((p) => p.id === state.currentId);
}

export function topicMap() {
  const map = {};
  for (const d of state.directions) map[d.key] = d.label;
  return map;
}

export function labelsFor(paper) {
  const map = topicMap();
  return (paper.topics || []).map((k) => map[k] || k).join(" / ") || "论文";
}

export function directionLabels() {
  return state.directions.filter((d) => d.enabled !== false).map((d) => d.label);
}
