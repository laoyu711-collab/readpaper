/* readpaper · 会议论文集：年份 → 会议 → 方向模块 → 论文 */
import * as api from "../core/api.js";
import { state } from "../core/store.js";
import { escapeHtml } from "../core/utils.js";

const $ = (s) => document.querySelector(s);
const TRACK_FALLBACK = [
  ["agent_security", "Agent 安全"],
  ["llm_safety", "LLM 安全 / 越狱"],
  ["interpretability", "可解释性与表征"],
  ["hallucination", "幻觉与可信"],
  ["detection_watermark", "AIGC 检测与水印"],
];
let meta = null;
let year = 2026;
let current = null; // {key,label,year,track,q,offset,total}
let seq = 0;
let buildTimer = null;

function trackLabels() {
  return meta?.tracks?.map((t) => [t.key, t.label]) || TRACK_FALLBACK;
}

async function ensureMeta(force = false) {
  if (force) meta = null;
  if (!meta) meta = await api.getConferenceMeta();
  state.conferenceMeta = meta;
  return meta;
}

function clearBuildTimer() {
  if (buildTimer) {
    clearInterval(buildTimer);
    buildTimer = null;
  }
}

function renderEmpty(status = {}) {
  $("#libYearTabs").innerHTML = "";
  $("#libConfCards").innerHTML = "";
  $("#libConfSummary").textContent = "尚未抓取";
  const box = document.createElement("div");
  box.className = "conf-index-empty";
  box.innerHTML = `
    <div class="conf-empty-mark">CONF</div>
    <h3>会议论文集还没有抓取</h3>
    <p>2024–2026 的安全四大与 AI 顶会索引需要一次联网抓取。点击后会在后台运行，期间不影响阅读和每日推荐；抓取完成后按年份、会议、方向模块浏览。<br>抓取使用 OpenAlex 免费额度；额度耗尽或被限流时会显示失败原因，可稍后重试。</p>
    <div class="conf-empty-actions">
      <button class="primary" id="libConfFetch">抓取顶会论文集</button>
      <span id="libConfFetchStatus"></span>
    </div>`;
  $("#libConfCards").appendChild(box);
  $("#libConfFetch").addEventListener("click", startFetch);
  const st = $("#libConfFetchStatus");
  if (status.status === "running") {
    st.textContent = "后台抓取中，请稍候…";
    $("#libConfFetch").disabled = true;
    pollBuild();
  } else if (status.status === "failed") {
    st.textContent = "上次抓取失败：" + (status.error || "未知错误");
  } else if (status.status === "done") {
    st.textContent = `抓取完成：${status.count || 0} 篇；刷新索引中…`;
  }
}

async function startFetch() {
  const btn = $("#libConfFetch");
  const st = $("#libConfFetchStatus");
  if (btn) btn.disabled = true;
  if (st) st.textContent = "启动中…";
  try {
    const res = await api.startConferenceBuild();
    if (!res.started && res.status?.status === "running") {
      if (st) st.textContent = "已有抓取任务在运行";
      pollBuild();
      return;
    }
    if (st) st.textContent = "后台抓取中，可能持续数分钟…";
    pollBuild();
  } catch (err) {
    if (st) st.textContent = "启动失败：" + err.message;
    if (btn) btn.disabled = false;
  }
}

function pollBuild() {
  clearBuildTimer();
  buildTimer = setInterval(async () => {
    try {
      const st = await api.getConferenceBuildStatus();
      if (st.status === "running") {
        const el = $("#libConfFetchStatus");
        if (el) el.textContent = "抓取中…已运行 " + (st.started_at || "").slice(11, 16);
        return;
      }
      clearBuildTimer();
      if (st.status === "done") {
        meta = null;
        await renderRoot(year);
      } else {
        const el = $("#libConfFetchStatus");
        const btn = $("#libConfFetch");
        if (el) el.textContent = "抓取失败：" + (st.error || "未知错误");
        if (btn) btn.disabled = false;
      }
    } catch (err) {
      // 网络抖动，继续轮询
    }
  }, 5000);
}

function yearTotal(y) {
  return (meta?.venues || []).reduce((n, v) => n + (v.years?.[String(y)] || 0), 0);
}

export async function renderRoot(y = year) {
  year = y;
  await ensureMeta();
  if (!meta.count) {
    const st = await api.getConferenceBuildStatus();
    renderEmpty(st);
    return;
  }
  clearBuildTimer();
  const tabs = $("#libYearTabs");
  tabs.innerHTML = "";
  (meta.years || [2024, 2025, 2026]).forEach((yy) => {
    const b = document.createElement("button");
    b.className = "year-chip" + (String(yy) === String(year) ? " active" : "");
    b.innerHTML = `${yy}<small>${yearTotal(yy)}</small>`;
    b.addEventListener("click", () => renderRoot(yy));
    tabs.appendChild(b);
  });

  const cards = $("#libConfCards");
  cards.innerHTML = "";
  (meta.venues || []).forEach((v) => {
    const n = v.years?.[String(year)] || 0;
    const trackCount = v.track_counts?.[String(year)] || {};
    const mods = Object.values(trackCount).filter((x) => x > 0).length;
    const card = document.createElement("button");
    card.className = "collection-card conf-collection" + (n ? "" : " empty");
    card.innerHTML = `
      <div class="collection-top"><span>${escapeHtml(v.kind.toUpperCase())}</span><span>${year}</span></div>
      <h3>${escapeHtml(v.label)}</h3>
      <p>${n ? `${n} 篇相关论文 · ${mods} 个方向模块` : "该年份暂无论文索引"}</p>
      <div class="collection-foot"><span>${n ? "查看论文集" : "暂无数据"}</span><span class="arrow">→</span></div>`;
    card.disabled = !n;
    if (n) card.addEventListener("click", () => openDetail(v.key, year));
    cards.appendChild(card);
  });
  $("#libConfSummary").textContent = `${year} 年 · ${yearTotal(year)} 篇 · 总索引 ${meta.count} 篇`;
}

function renderTracks() {
  const box = $("#libConfTracks");
  box.innerHTML = "";
  const counts = current.counts || {};
  const total = current.yearTotal || 0;
  const mk = (key, label, n) => {
    const b = document.createElement("button");
    b.className = "conf-track" + (current.track === key ? " active" : "");
    b.innerHTML = `${label}<small>${n}</small>`;
    b.addEventListener("click", () => {
      current.track = key;
      renderTracks();
      load(true);
    });
    box.appendChild(b);
  };
  mk("", "全部", total);
  trackLabels().forEach(([key, label]) => mk(key, label, counts[key] || 0));
}

function authorsLine(authors) {
  const list = (authors || []).slice(0, 5).join(", ");
  return list + ((authors || []).length > 5 ? " 等" : "");
}

function renderRecords() {
  const list = $("#libConfList");
  list.innerHTML = "";
  if (!current.records.length) {
    list.innerHTML = '<p class="conf-empty">没有匹配的论文。换一个方向模块或关键词。</p>';
  }
  const labels = Object.fromEntries(trackLabels());
  current.records.forEach((r) => {
    const card = document.createElement("article");
    card.className = "conf-paper";
    const zh = r.abstract_zh
      ? `<div class="conf-zh">${escapeHtml(r.abstract_zh)}</div>`
      : '<div class="conf-zh muted">中文摘要尚未生成。</div>';
    card.innerHTML = `
      <div class="conf-paper-meta">
        <span class="topic">${escapeHtml(labels[r.track] || r.track)}</span>
        <span>${escapeHtml(r.conference_label)} ${r.year}</span>
        <span>引用 ${r.cited_by_count || 0}</span>
      </div>
      <h3>${escapeHtml(r.title)}</h3>
      <p class="conf-authors">${escapeHtml(authorsLine(r.authors))}</p>
      <p class="conf-affs">${escapeHtml((r.affiliations || []).slice(0, 4).join(" · ") || "单位待补充")}</p>
      <details class="conf-abstract">
        <summary>摘要</summary>
        <p>${escapeHtml(r.abstract)}</p>
        ${zh}
      </details>
      <div class="conf-actions">
        ${r.url ? `<a href="${escapeHtml(r.url)}" target="_blank" rel="noreferrer">官方页面 ↗</a>` : ""}
        <button class="conf-translate" data-id="${escapeHtml(r.id)}">${r.abstract_zh ? "重新翻译摘要" : "翻译摘要"}</button>
        <button class="conf-import" data-id="${escapeHtml(r.id)}">加入候选</button>
        <span class="conf-action-status" data-status="${escapeHtml(r.id)}"></span>
      </div>`;
    card.querySelector(".conf-translate").addEventListener("click", () => translate(r, card));
    card.querySelector(".conf-import").addEventListener("click", () => importPaper(r, card));
    list.appendChild(card);
  });
  $("#libConfCount").textContent = `${current.total} 篇 · 已显示 ${current.records.length}`;
  $("#libConfMore").hidden = current.records.length >= current.total;
}

async function translate(rec, card) {
  const btn = card.querySelector(".conf-translate");
  const status = card.querySelector("[data-status]");
  btn.disabled = true;
  status.textContent = "翻译中…";
  try {
    const data = await api.translateConference(rec.id);
    rec.abstract_zh = data.abstract_zh;
    const box = card.querySelector(".conf-zh");
    if (box) {
      box.className = "conf-zh";
      box.textContent = data.abstract_zh;
    }
    btn.textContent = "重新翻译摘要";
    status.textContent = "已翻译";
  } catch (err) {
    status.textContent = "翻译失败：" + err.message;
  } finally {
    btn.disabled = false;
  }
}

async function importPaper(rec, card) {
  const btn = card.querySelector(".conf-import");
  const status = card.querySelector("[data-status]");
  btn.disabled = true;
  status.textContent = "加入中…";
  try {
    const data = await api.importConferenceIndex(rec.id);
    btn.textContent = "已加入候选";
    status.textContent = `候选库存 ${data.inventory?.available ?? "—"} 篇`;
  } catch (err) {
    btn.disabled = false;
    status.textContent = "失败：" + err.message;
  }
}

async function load(reset = false) {
  if (reset) {
    current.offset = 0;
    current.records = [];
  }
  const my = ++seq;
  const data = await api.getConferences({
    conference: current.key,
    year: current.year,
    track: current.track,
    q: current.q,
    offset: current.offset,
    limit: 50,
  });
  if (my !== seq) return;
  current.total = data.total;
  current.records = current.records.concat(data.records || []);
  current.offset = current.records.length;
  renderRecords();
}

export async function openDetail(key, y) {
  await ensureMeta();
  const v = meta.venues.find((x) => x.key === key);
  const counts = v?.track_counts?.[String(y)] || {};
  const total = v?.years?.[String(y)] || 0;
  current = { key, label: v?.label || key, year: y, track: "", q: "", offset: 0, total: 0, records: [], counts, yearTotal: total };
  $("#libHome").hidden = true;
  $("#libDaily").hidden = true;
  $("#libConference").hidden = false;
  $("#libConfTitle").textContent = `${v?.label || key} · ${y}`;
  $("#libConfSub").textContent = `${total} 篇与 LLM/Agent 安全、可解释性相关的论文；按方向模块浏览，点击摘要可展开。`;
  $("#libConfSearch").value = "";
  renderTracks();
  await load(true);
}

function showHome() {
  current = null;
  $("#libConference").hidden = true;
  $("#libHome").hidden = false;
  renderRoot(year);
}

export function init() {
  $("#libBackConf").addEventListener("click", showHome);
  $("#libConfMore").addEventListener("click", () => load(false));
  let timer = null;
  $("#libConfSearch").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (!current) return;
      current.q = e.target.value.trim();
      load(true);
    }, 350);
  });
}

export { showHome };
