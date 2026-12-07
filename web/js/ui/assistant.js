/* readpaper · AI assistant: one conversation per paper */
import * as api from "../core/api.js";
import { state, currentPaper } from "../core/store.js";
import { clamp } from "../core/utils.js";

const $ = (s) => document.querySelector(s);
const saveTimers = {};
const hydrated = new Set();

function open() {
  state.aiOpen = true;
  $("#aiDrawer").hidden = false;
  $("#aiBtn").classList.add("active");
  document.body.classList.add("ai-open");
  setTimeout(() => $("#aiInput").focus(), 80);
  $("#aiLog").scrollTop = $("#aiLog").scrollHeight;
}

function close() {
  state.aiOpen = false;
  $("#aiDrawer").hidden = true;
  $("#aiBtn").classList.remove("active");
  document.body.classList.remove("ai-open");
}

function toggle() {
  if (state.aiOpen) close();
  else open();
}

function setContext() {
  const p = currentPaper();
  $("#aiContext").textContent = p
    ? `当前 · ${p.title_zh || p.title}　｜　会话独立保存`
    : "选择一篇论文后开始";
}

async function loadFor(id) {
  if (!id) {
    renderChat();
    return;
  }
  if (hydrated.has(id)) {
    renderChat();
    return;
  }
  try {
    const data = await api.getChat(id);
    state.chats[id] = data.messages || [];
  } catch {
    state.chats[id] = state.chats[id] || [];
  }
  hydrated.add(id);
  if (state.currentId === id) renderChat();
}

function persist(id) {
  if (!id) return;
  clearTimeout(saveTimers[id]);
  saveTimers[id] = setTimeout(() => {
    api.saveChat(id, state.chats[id] || []).catch(() => {});
  }, 350);
}

function renderChat() {
  const p = currentPaper();
  const log = $("#aiLog");
  log.innerHTML = "";
  const msgs = (p && state.chats[p.id]) || [];
  if (!msgs.length) {
    log.innerHTML = '<div class="chat-hint">这篇论文还没有对话。<br>选中摘要或引言里的文字，可以翻译、解释或追问。</div>';
    return;
  }
  msgs.forEach((m) => append(m.role, m.content, { save: false, dom: true }));
  log.scrollTop = log.scrollHeight;
}

function append(role, content, { save = true, pid = state.currentId, dom = true } = {}) {
  if (dom && pid === state.currentId) {
    const log = $("#aiLog");
    log.querySelector(".chat-hint")?.remove();
    const div = document.createElement("div");
    div.className = "msg " + role;
    div.textContent = content;
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
  }
  if (save && pid) {
    (state.chats[pid] ||= []).push({ role, content, ts: new Date().toISOString() });
    persist(pid);
  }
}

function short(text, n = 90) {
  const t = text.replace(/\s+/g, " ").trim();
  return t.length > n ? t.slice(0, n) + "…" : t;
}

async function run({ text, mode = "ask", question = "", display }) {
  const p = currentPaper();
  if (!p) {
    open();
    append("error", "请先选择一篇论文。", { save: false });
    return;
  }
  const pid = p.id;
  open();
  $("#aiContext").textContent = `当前 · ${p.title_zh || p.title}　｜　会话独立保存`;
  append("user", display || text, { pid });
  const pending = append("assistant", "思考中…", { save: false, pid });
  pending?.classList.add("loading");
  $("#aiSend").disabled = true;
  try {
    const res = await api.llm({
      text,
      mode,
      question: question || text,
      paper_title: p.title,
      paper_abstract: $("#useCtx").checked ? p.abstract : "",
    });
    pending?.remove();
    const current = state.currentId === pid;
    append("assistant", res.answer, { pid, dom: current });
  } catch (err) {
    pending?.remove();
    append("error", "调用失败：" + err.message + "\n可在设置中检查 LLM 接口。", { pid, save: false, dom: state.currentId === pid });
  } finally {
    $("#aiSend").disabled = false;
  }
}

function translate(text) {
  return run({ text, mode: "translate", display: `翻译：${short(text)}` });
}

function explain(text) {
  return run({
    text,
    mode: "ask",
    question: "请解释这段内容，并说明它在论文论证中的作用。",
    display: `解释：${short(text)}`,
  });
}

function sendInput() {
  const input = $("#aiInput");
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  run({ text, mode: "ask", question: text });
}

function followup(text) {
  open();
  const input = $("#aiInput");
  input.value = `关于这段内容：\n“${short(text, 500)}”\n我的问题：`;
  input.focus();
}

async function translateClipboard() {
  try {
    const text = (await navigator.clipboard.readText()).trim();
    if (!text) throw new Error("剪贴板为空");
    translate(text);
  } catch (err) {
    open();
    append("error", "无法读取剪贴板：" + err.message + "\n可选中文字后 Ctrl+C，再点此按钮；或直接粘贴到输入框。", { save: false });
  }
}

/* --------------------------------------------------------------- selection */
function hidePop() {
  $("#selPop").hidden = true;
}

function bindSelection() {
  document.addEventListener("mouseup", () => {
    setTimeout(() => {
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed) return hidePop();
      const text = sel.toString().trim();
      if (text.length < 6) return hidePop();
      const node = sel.anchorNode;
      const el = node && (node.nodeType === 1 ? node : node.parentElement);
      if (!el || !el.closest(".selectable")) return hidePop();
      const rect = sel.getRangeAt(0).getBoundingClientRect();
      if (!rect.width) return hidePop();
      const pop = $("#selPop");
      pop.hidden = false;
      pop.dataset.text = text.slice(0, 4000);
      pop.style.left = clamp(rect.left + rect.width / 2 - 70, 8, window.innerWidth - 180) + "px";
      let top = rect.bottom + 7;
      if (top > window.innerHeight - 48) top = Math.max(8, rect.top - 42);
      pop.style.top = top + "px";
    }, 10);
  });
  document.addEventListener("mousedown", (e) => {
    if (!e.target.closest("#selPop")) hidePop();
  });
  $("#selPop").addEventListener("mousedown", (e) => e.preventDefault());
  document.querySelectorAll("#selPop button").forEach((b) => {
    b.addEventListener("click", () => {
      const text = $("#selPop").dataset.text || "";
      hidePop();
      if (b.dataset.act === "translate") translate(text);
      else if (b.dataset.act === "explain") explain(text);
      else followup(text);
    });
  });
}

export function init() {
  $("#aiBtn").addEventListener("click", toggle);
  $("#aiClose").addEventListener("click", close);
  $("#aiNew").addEventListener("click", async () => {
    const p = currentPaper();
    if (!p) return;
    state.chats[p.id] = [];
    hydrated.add(p.id);
    try { await api.clearChat(p.id); } catch { /* ignore */ }
    renderChat();
  });
  $("#aiSend").addEventListener("click", sendInput);
  $("#aiInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendInput();
    }
  });
  document.querySelectorAll("#aiQuick button").forEach((b) => {
    b.addEventListener("click", () => run({ text: b.dataset.q, mode: "ask", question: b.dataset.q }));
  });
  $("#clipBtn").addEventListener("click", translateClipboard);
  bindSelection();
}

export { open, close, toggle, setContext, renderChat, loadFor, translate, explain };
