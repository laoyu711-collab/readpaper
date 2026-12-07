/* readpaper · notes (markdown editor + live preview) */
import * as api from "../core/api.js";
import { state, emit, currentPaper } from "../core/store.js";
import { authorLine } from "../core/utils.js";
import { renderMarkdown } from "../core/markdown.js";

const $ = (s) => document.querySelector(s);
const TEMPLATES = {
  method: "## 方法\n- 核心思路：\n- 关键组件 / 训练目标：\n- 与已有工作的区别：\n",
  finding: "## 主要发现\n- \n- \n- 证据强度：\n",
  limit: "## 局限与疑问\n- 假设是否成立：\n- 实验是否覆盖真实场景：\n- 我还需要补读的实验：\n",
  idea: "## 对我的启发\n- 可以复用的方法：\n- 可以跟进的选题：\n- 与我的课题的关系：\n",
  all: "# 一句话总结\n\n\n## 问题与动机\n\n\n## 方法与关键设计\n\n\n## 实验与证据\n\n\n## 结论与局限\n\n\n## 对我的启发\n\n",
};

let saveTimer = null;
let saveSeq = 0;
let loadedId = null;

function wordCount() {
  $("#wordCount").textContent = `${$("#notesInput").value.trim().length} 字符`;
}

function updatePreview() {
  const text = $("#notesInput").value;
  const box = $("#notesPreview");
  if (!text.trim()) {
    box.innerHTML = '<div class="md-empty">开始写 Markdown，右侧会实时渲染。支持标题、列表、引用、代码块、表格和链接。</div>';
    return;
  }
  box.innerHTML = renderMarkdown(text);
}

function setView(view) {
  const editor = $("#notesEditor");
  editor.classList.remove("view-edit", "view-split");
  editor.classList.add("view-" + view);
  document.querySelectorAll("#notesViewToggle button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  localStorage.setItem("rp-notes-view", view);
  if (view === "split") updatePreview();
}

async function load(id) {
  clearTimeout(saveTimer);
  loadedId = id;
  $("#notesInput").value = "";
  $("#saveStatus").textContent = "加载中…";
  try {
    const data = await api.getSummary(id);
    if (loadedId !== id) return;
    $("#notesInput").value = data.content || "";
    $("#saveStatus").textContent = data.content ? "已保存" : "未保存";
  } catch {
    $("#saveStatus").textContent = "加载失败";
  }
  wordCount();
  updatePreview();
}

function scheduleSave() {
  const p = currentPaper();
  if (!p) return;
  const id = p.id;
  const content = $("#notesInput").value;
  $("#saveStatus").textContent = "输入中…";
  wordCount();
  clearTimeout(saveTimer);
  const seq = ++saveSeq;
  saveTimer = setTimeout(async () => {
    $("#saveStatus").textContent = "保存中…";
    try {
      const res = await api.saveSummary(id, content);
      if (seq === saveSeq) {
        const t = new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
        $("#saveStatus").textContent = "已保存 " + t;
      }
      const paper = state.papers.find((x) => x.id === id);
      if (paper) {
        paper.has_summary = res.chars > 0;
        paper.summary_chars = res.chars;
      }
      emit("notes:saved", { id, chars: res.chars });
    } catch {
      $("#saveStatus").textContent = "保存失败";
    }
  }, 800);
}

function insertTemplate(kind) {
  const ta = $("#notesInput");
  const tpl = TEMPLATES[kind] || "";
  if (!ta.value.trim()) ta.value = tpl;
  else {
    const pos = ta.selectionEnd ?? ta.value.length;
    ta.value = ta.value.slice(0, pos) + "\n" + tpl + ta.value.slice(pos);
  }
  ta.focus();
  ta.selectionStart = ta.selectionEnd = ta.value.length;
  scheduleSave();
  updatePreview();
}

function exportMd() {
  const p = currentPaper();
  if (!p) return;
  const md = [
    `# ${p.title}`,
    p.title_zh ? `> ${p.title_zh}` : "",
    "",
    `- 作者：${authorLine(p)}`,
    `- 单位：${(p.affiliations || []).join("；")}`,
    `- 来源：${p.venue}`,
    `- arXiv：${p.abs_url || p.arxiv_id}`,
    `- 日期：${p.date}`,
    "",
    "## 摘要（中文）",
    "",
    p.abstract_zh || "",
    "",
    "## 我的笔记",
    "",
    $("#notesInput").value || "（尚未填写）",
    "",
  ].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([md], { type: "text/markdown;charset=utf-8" }));
  a.download = `${p.id}-readpaper.md`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}

export function init() {
  $("#notesInput").addEventListener("input", () => {
    updatePreview();
    scheduleSave();
  });
  document.querySelectorAll(".tpl-group button").forEach((b) => {
    b.addEventListener("click", () => insertTemplate(b.dataset.tpl));
  });
  $("#exportBtn").addEventListener("click", exportMd);
  document.querySelectorAll("#notesViewToggle button").forEach((b) => {
    b.addEventListener("click", () => setView(b.dataset.view));
  });
  const saved = localStorage.getItem("rp-notes-view");
  const fallback = window.matchMedia("(max-width: 900px)").matches ? "edit" : "split";
  setView(saved === "edit" || saved === "split" ? saved : fallback);
  updatePreview();
}

export { load };
