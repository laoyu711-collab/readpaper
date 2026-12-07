/* readpaper · topbar + paper views */
import * as api from "../core/api.js";
import { state, emit, on, currentPaper, paperIndex, labelsFor } from "../core/store.js";
import { authorLine, escapeHtml } from "../core/utils.js";

const $ = (s) => document.querySelector(s);
const GUIDE = [
  ["motivation", "🎯 研究动机"],
  ["problem", "❓ 解决问题"],
  ["observation", "🔍 现象分析"],
  ["method", "🛠️ 主要方法"],
  ["experiments", "📊 数据与实验"],
  ["contributions", "⭐ 主要贡献"],
];

let loadedPdfId = null;

function render() {
  const p = currentPaper();
  if (!p) {
    $("#emptyState").hidden = false;
    ["pdfView", "textView", "notesView"].forEach((v) => ($("#" + v).hidden = true));
    $("#paperTitle").textContent = "选择一篇论文";
    $("#paperMeta").textContent = "";
    $("#posText").textContent = "0/0";
    return;
  }
  $("#emptyState").hidden = true;

  $("#paperTitle").textContent = p.title_zh || p.title;
  $("#paperTitle").title = p.title;
  $("#paperMeta").textContent = `${labelsFor(p)} · ${p.venue || "arXiv"}`;
  const idx = paperIndex();
  $("#posText").textContent = `${idx + 1}/${state.papers.length}`;
  $("#prevBtn").disabled = idx <= 0;
  $("#nextBtn").disabled = idx >= state.papers.length - 1;

  const hasPdf = p.has_pdf !== false && !!p.pdf_local;
  const pdfSrc = hasPdf ? "/" + p.pdf_local + "#view=FitH" : "";
  if (hasPdf) {
    if (loadedPdfId !== p.id) {
      $("#pdfFrame").src = pdfSrc;
      loadedPdfId = p.id;
    }
    $("#pdfFrame").hidden = false;
    $("#pdfMissing").hidden = true;
    $(".pdf-tools").hidden = false;
    $("#pdfUploadStatus").textContent = "";
  } else {
    $("#pdfFrame").hidden = true;
    $("#pdfMissing").hidden = false;
    $(".pdf-tools").hidden = true;
    $("#pdfMissingText").textContent = `${p.venue || "会议"} · 该论文以题录与摘要进入推荐，暂无本地全文。`;
    $("#pdfPathHint").textContent = `papers/${p.date}/${p.id}.pdf`;
    $("#pdfOfficialLink").href = p.abs_url || "#";
    $("#pdfUploadStatus").textContent = "";
  }
  $("#heroPdfLink").hidden = !hasPdf;
  $("#heroAttach").hidden = hasPdf;
  $("#heroAttach").onclick = () => $("#pdfUpload").click();

  $("#heroTopic").textContent = labelsFor(p);
  $("#heroVenue").textContent = p.venue || "arXiv";
  $("#heroDate").textContent = p.date;
  $("#heroTitleZh").textContent = p.title_zh || p.title;
  $("#heroTitleEn").textContent = p.title_zh ? p.title : "";
  $("#heroTitleEn").hidden = !p.title_zh;
  $("#heroAuthors").textContent = authorLine(p);
  $("#heroAffil").textContent = (p.affiliations || []).join("；") || "论文未标注单位";
  $("#heroPdfLink").hidden = !hasPdf;
  $("#heroPdfLink").href = pdfSrc;
  $("#heroArxivLink").href = p.abs_url || `https://arxiv.org/abs/${p.arxiv_id}`;
  $("#heroArxivLink").textContent = p.arxiv_id ? "arXiv ↗" : "官方页 ↗";

  const marked = state.read.has(p.id);
  $("#heroMark").textContent = marked ? "★ 已读" : "☆ 标记已读";
  $("#heroMark").classList.toggle("on", marked);

  $("#absEn").textContent = p.abstract || "";
  $("#absZh").textContent = p.abstract_zh || "";
  $("#introEn").textContent = p.intro || "";
  $("#introZh").textContent = p.intro_zh || "";

  const notes = [];
  if (p.intro_note) notes.push(p.intro_note);
  else if (p.intro_truncated) notes.push("原文 Introduction 较长，此处为节选；完整内容见 PDF。");
  $("#introNote").hidden = notes.length === 0;
  $("#introNote").textContent = notes.join(" ");

  const guide = p.guide || {};
  const items = GUIDE.filter(([k]) => guide[k]);
  $("#guideCard").hidden = items.length === 0;
  $("#guideBody").innerHTML = items
    .map(([k, label]) => `<div class="guide-item"><b>${label}</b>${escapeHtml(guide[k])}</div>`)
    .join("");

  showMode(state.mode);
}

function showMode(mode) {
  if (mode !== "pdf" && state.immersive) setImmersive(false);
  state.mode = mode;
  $("#pdfView").hidden = mode !== "pdf";
  $("#textView").hidden = !["abstract", "intro"].includes(mode);
  $("#notesView").hidden = mode !== "notes";
  $("#abstractBlock").hidden = mode !== "abstract";
  $("#introBlock").hidden = mode !== "intro";
  document.querySelectorAll("#modes button").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
  if (mode === "notes") emit("notes:shown");
}

function setImmersive(on) {
  state.immersive = on;
  document.body.classList.toggle("immersive", on);
  $("#exitImmersive").hidden = !on;
  $("#immersiveBtn").textContent = on ? "⤡" : "⛶";
  if (on && state.mode !== "pdf") showMode("pdf");
}

function step(delta) {
  const target = state.papers[paperIndex() + delta];
  if (target) emit("select", target.id);
}

async function copyCitation() {
  const p = currentPaper();
  if (!p) return;
  const idPart = p.arxiv_id ? `arXiv:${p.arxiv_id}` : `${p.venue}, ${p.published || p.date}`;
  const text = `${authorLine(p)}. ${p.title}. ${idPart}, ${p.published || p.date}.`;
  try {
    await navigator.clipboard.writeText(text);
    $("#heroCopy").textContent = "已复制";
  } catch {
    $("#heroCopy").textContent = "复制失败";
  }
  setTimeout(() => ($("#heroCopy").textContent = "复制引用"), 1400);
}

function uploadPaperPdf(file) {
  const p = currentPaper();
  if (!p || !file) return;
  if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
    $("#pdfUploadStatus").textContent = "仅支持 PDF";
    return;
  }
  if (file.size > 80 * 1024 * 1024) {
    $("#pdfUploadStatus").textContent = "PDF 需小于 80MB";
    return;
  }
  const reader = new FileReader();
  reader.onload = async () => {
    $("#pdfUploadStatus").textContent = "上传并抽取引言…";
    try {
      const data = await api.uploadPaperPdf({ id: p.id, date: p.date, data: reader.result });
      const idx = paperIndex();
      Object.assign(state.papers[idx], data.paper, { has_pdf: true });
      loadedPdfId = null;
      $("#pdfUploadStatus").textContent = "已补充 PDF";
      render();
    } catch (err) {
      $("#pdfUploadStatus").textContent = "上传失败：" + err.message;
    }
  };
  reader.readAsDataURL(file);
}

function toggleMark() {
  const p = currentPaper();
  if (!p) return;
  if (state.read.has(p.id)) state.read.delete(p.id);
  else state.read.add(p.id);
  localStorage.setItem("rp-read", JSON.stringify([...state.read]));
  render();
}

export function init() {
  document.querySelectorAll("#modes button").forEach((b) => {
    b.addEventListener("click", () => showMode(b.dataset.mode));
  });
  $("#prevBtn").addEventListener("click", () => step(-1));
  $("#nextBtn").addEventListener("click", () => step(1));
  $("#immersiveBtn").addEventListener("click", () => setImmersive(true));
  $("#exitImmersive").addEventListener("click", () => setImmersive(false));
  $("#heroCopy").addEventListener("click", copyCitation);
  $("#heroMark").addEventListener("click", toggleMark);
  $("#pdfUpload").addEventListener("change", (e) => {
    uploadPaperPdf(e.target.files && e.target.files[0]);
    e.target.value = "";
  });
  $("#paperTitle").addEventListener("click", () => {
    if (state.mode !== "abstract") showMode("abstract");
  });
  on("topics:changed", render);
}

export { render, showMode, setImmersive, step };
