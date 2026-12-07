/* readpaper · home dashboard */
import * as api from "../core/api.js";
import { state, emit, on, labelsFor } from "../core/store.js";
import { escapeHtml } from "../core/utils.js";

const $ = (s) => document.querySelector(s);
let pushing = false;
let toastTimer = null;

function latest() {
  const dates = [...new Set(state.papers.map((p) => p.date))].sort().reverse();
  return dates[0] || "";
}

function renderStats() {
  const day = latest();
  const papers = state.papers.filter((p) => p.date === day);
  const notes = state.papers.filter((p) => p.has_summary).length;
  const topics = state.directions.filter((d) => d.enabled !== false).length;
  $("#statPapers").textContent = papers.length;
  $("#statRead").textContent = state.papers.filter((p) => state.read.has(p.id)).length;
  $("#statNotes").textContent = notes;
  $("#statTopics").textContent = topics;
  $("#homeDate").textContent = day ? day.replace(/-/g, ".") : "—";
  $("#todayMeta").textContent = day ? `${day.replace(/-/g, ".")} · ${papers.length} 篇` : "暂无";
}

function renderToday() {
  const day = latest();
  const papers = state.papers.filter((p) => p.date === day);
  const list = $("#todayList");
  list.innerHTML = "";
  papers.forEach((p, i) => {
    const li = document.createElement("li");
    li.className = "today-item";
    li.innerHTML = `
      <span class="today-idx">${String(i + 1).padStart(2, "0")}</span>
      <div class="today-main">
        <div class="meta"><span class="topic">${escapeHtml(labelsFor(p))}</span><span>${escapeHtml(p.venue || "arXiv")}</span></div>
        <h3>${escapeHtml(p.title_zh || p.title)}</h3>
        <p>${escapeHtml((p.affiliations || [])[0] || "—")} · ${escapeHtml(p.tldr || "")}</p>
      </div>
      <button class="today-go">阅读</button>`;
    li.addEventListener("click", () => emit("select", p.id));
    list.appendChild(li);
  });
}

function moduleCard({ index, title, desc, foot, action }) {
  const el = document.createElement("button");
  el.className = "module-card";
  el.innerHTML = `
    <div class="module-top"><span>${index}</span><span>MODULE</span></div>
    <h3>${title}</h3>
    <p>${desc}</p>
    <div class="module-foot"><span>${foot}</span><span class="arrow">→</span></div>`;
  el.addEventListener("click", action);
  return el;
}

function renderModules() {
  const box = $("#moduleGrid");
  box.innerHTML = "";
  const notes = state.papers.filter((p) => p.has_summary).length;
  const topics = state.directions.filter((d) => d.enabled !== false).length;
  const cfg = state.config || {};
  box.appendChild(moduleCard({
    index: "01", title: "论文库",
    desc: "每日推荐论文集，以及 2024–2026 顶会论文索引；按会议、年份与方向模块检索。",
    foot: `${state.papers.length} 篇推荐`,
    action: () => emit("navigate", "library"),
  }));
  box.appendChild(moduleCard({
    index: "02", title: "检索与推送",
    desc: "批量检索储备约两周，工作日从库存推荐 5 篇；仅低库存补货。",
    foot: `${topics} 个类型启用`,
    action: () => emit("navigate", { route: "settings", section: "topics" }),
  }));
  box.appendChild(moduleCard({
    index: "03", title: "模型接口",
    desc: "配置 OpenAI 兼容或 Anthropic 协议，用于翻译与问答。",
    foot: cfg.model || "未配置",
    action: () => emit("navigate", { route: "settings", section: "llm" }),
  }));
  box.appendChild(moduleCard({
    index: "04", title: "阅读笔记",
    desc: "回看每篇论文的总结、疑问与可跟进的想法。",
    foot: `${notes} 篇有笔记`,
    action: () => emit("navigate", "notes"),
  }));
}

export function render() {
  renderStats();
  renderToday();
  renderModules();
}

function showToast(message, ms = 5000) {
  const el = $("#toast");
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, ms);
}

function resetPushButton(text = "推送今日论文") {
  const btn = $("#pushBtn");
  if (btn) {
    btn.disabled = false;
    btn.textContent = text;
  }
}

function pollPush() {
  const btn = $("#pushBtn");
  pushing = true;
  let ticks = 0;
  const timer = setInterval(async () => {
    ticks += 1;
    if (ticks > 225) {
      clearInterval(timer);
      pushing = false;
      showToast("推送耗时过长，请稍后到论文库查看");
      resetPushButton();
      return;
    }
    try {
      const st = await api.getPushStatus();
      if (st.state && st.state.status === "failed") {
        clearInterval(timer);
        pushing = false;
        showToast(st.state.error || "推送失败，请稍后重试");
        resetPushButton();
        return;
      }
      if (st.action === "ready") {
        clearInterval(timer);
        showToast(st.message || "推送完成");
        setTimeout(() => location.reload(), 1200);
        return;
      }
      btn.textContent = `准备中… 库存 ${st.inventory?.available ?? "—"} 篇`;
    } catch (err) { /* 网络波动时继续轮询 */ }
  }, 4000);
}

async function pushPapers() {
  if (pushing) return;
  const btn = $("#pushBtn");
  const old = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "检查中…";
  }
  try {
    const st = await api.getPushStatus();
    if (st.inventory) showToast(`库存 ${st.inventory.available} 篇，可推荐约 ${st.inventory.recommendation_days} 个工作日`);
    if (st.action === "ready" || st.action === "weekend") {
      showToast(st.message);
      return;
    }
    if (st.action === "running") {
      showToast(st.message);
      pollPush();
      return;
    }
    const res = await api.startPush();
    if (res.weekend) {
      showToast(res.message || "周末不推送论文");
      return;
    }
    if (res.ready) {
      showToast(res.message || "五篇已准备完毕");
      return;
    }
    showToast(res.message || "已开始推送");
    pollPush();
  } catch (err) {
    showToast("推送请求失败：" + err.message);
  } finally {
    if (!pushing && btn) {
      btn.disabled = false;
      btn.textContent = old || "推送今日论文";
    }
  }
}

export function init() {
  on("render", render);
  $("#continueBtn").addEventListener("click", () => {
    const remembered = localStorage.getItem("rp-last");
    const target = state.papers.find((p) => p.id === remembered) || state.papers[0];
    if (target) emit("select", target.id);
  });
  $("#pushBtn").addEventListener("click", pushPapers);
}
