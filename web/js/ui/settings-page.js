/* readpaper · settings page */
import * as api from "../core/api.js";
import { state, emit } from "../core/store.js";
import { applyAppearance } from "../core/appearance.js";
import { escapeHtml } from "../core/utils.js";

const $ = (s) => document.querySelector(s);
let draft = [];
let backgrounds = [];

function showSection(section) {
  document.querySelectorAll("#settingsNav button").forEach((b) => b.classList.toggle("active", b.dataset.section === section));
  $("#settingsLLM").hidden = section !== "llm";
  $("#settingsTopics").hidden = section !== "topics";
  $("#settingsPreferences").hidden = section !== "preferences";
  $("#settingsAppearance").hidden = section !== "appearance";
}

function updateTopicsSummary() {
  const enabled = draft.filter((d) => d.enabled !== false).length;
  $("#topicsSummary").textContent = `${draft.length} 个类型 · ${enabled} 个启用`;
}

function renderTopics() {
  const box = $("#topicsList");
  box.innerHTML = "";
  draft.forEach((d, i) => {
    const row = document.createElement("div");
    row.className = "topic-row";
    row.innerHTML = `
      <div class="topic-row-head">
        <span class="topic-index">${String(i + 1).padStart(2, "0")}</span>
        <input class="t-label" data-f="label" value="${escapeHtml(d.label || "")}" placeholder="类型名称">
        <label class="toggle"><input type="checkbox" data-f="enabled" ${d.enabled !== false ? "checked" : ""}> 启用</label>
        <button class="topic-del" title="删除">删除</button>
      </div>
      <div class="topic-fields">
        <label class="topic-field-block">
          <span>检索词 · 每行一条，最多 4 条</span>
          <textarea data-f="queries" rows="2" placeholder="jailbreak large language model">${escapeHtml((d.queries || []).join("\n"))}</textarea>
        </label>
        <label class="topic-field-block">
          <span>相关性正则 · 可留空</span>
          <input type="text" data-f="keywords" value="${escapeHtml(d.keywords || "")}" placeholder="jailbreak|red team|refusal">
        </label>
      </div>`;
    row.querySelectorAll("[data-f]").forEach((el) => {
      const f = el.dataset.f;
      const evName = el.tagName === "TEXTAREA" || el.type === "text" ? "input" : "change";
      el.addEventListener(evName, () => {
        if (f === "enabled") d.enabled = el.checked;
        else if (f === "queries") d.queries = el.value.split("\n").map((x) => x.trim()).filter(Boolean);
        else d[f] = el.value.trim();
        updateTopicsSummary();
      });
    });
    row.querySelector(".topic-del").addEventListener("click", () => {
      draft.splice(i, 1);
      renderTopics();
    });
    box.appendChild(row);
  });
  updateTopicsSummary();
}

async function loadConfig() {
  try {
    const cfg = await api.getConfig();
    state.config = cfg;
    $("#cfgProtocol").value = cfg.protocol || "openai";
    $("#cfgBase").value = cfg.base_url || "";
    $("#cfgModel").value = cfg.model || "";
    $("#cfgKey").value = "";
    $("#cfgStatus").textContent = cfg.has_key ? "已配置密钥" : "尚未配置密钥";
  } catch (err) {
    $("#cfgStatus").textContent = "读取配置失败：" + err.message;
  }
}

async function saveLLM() {
  const body = {
    protocol: $("#cfgProtocol").value,
    base_url: $("#cfgBase").value.trim(),
    model: $("#cfgModel").value.trim(),
  };
  const key = $("#cfgKey").value.trim();
  if (key) body.api_key = key;
  try {
    const data = await api.saveConfig(body);
    state.config = data;
    $("#cfgStatus").textContent = "已保存" + (data.has_key ? "（密钥已配置）" : "");
    emit("render");
  } catch (err) {
    $("#cfgStatus").textContent = "保存失败：" + err.message;
  }
}

async function saveTopics() {
  $("#topicsStatus").textContent = "保存中…";
  try {
    const data = await api.saveTopics({ directions: draft, candidates_per_query: 50, abs_fetch_limit: 45 });
    state.directions = data.directions;
    draft = data.directions.map((d) => ({ ...d, queries: [...d.queries] }));
    renderTopics();
    $("#topicsStatus").textContent = "已保存，下一次抓取生效";
    emit("topics:changed");
  } catch (err) {
    $("#topicsStatus").textContent = "保存失败：" + err.message;
  }
}

function addTopic() {
  draft.push({ key: "", label: "新的推送类型", queries: [], keywords: "", enabled: true });
  renderTopics();
}

function formatInstitutions(items) {
  return (items || []).map((i) => `${i.name}${(i.aliases || []).length ? " | " + i.aliases.join(", ") : ""}`).join("\n");
}

function parseInstitutions(text) {
  return (text || "").split("\n").map((line) => line.trim()).filter(Boolean).map((line) => {
    const [name, aliases] = line.split("|");
    return {
      name: name.trim(),
      aliases: (aliases || "").split(",").map((x) => x.trim()).filter(Boolean),
    };
  });
}

function renderInventory(inv) {
  if (!inv) return;
  $("#prefInventory").textContent = `当前库存 ${inv.available} 篇（有 PDF ${inv.with_pdf} 篇 / 待补充 ${inv.without_pdf} 篇），约可推荐 ${inv.recommendation_days} 个工作日。`;
}

async function loadPreferences() {
  try {
    const data = await api.getPreferences();
    state.preferences = data;
    const p = data.policy;
    $("#prefInstitutions").value = formatInstitutions(p.institutions);
    $("#prefConferences").value = (p.conferences || []).join("\n");
    $("#prefWindow").value = p.arxiv_window_days;
    $("#prefTarget").value = p.target_stock;
    $("#prefLow").value = p.low_watermark;
    $("#prefLlm").value = p.auto_llm_calls_per_day;
    $("#prefNoPdf").checked = !!p.allow_no_pdf;
    $("#prefPreferConf").checked = !!p.prefer_conference;
    renderInventory(data.inventory);
  } catch (err) {
    $("#prefStatus").textContent = "读取文献偏好失败：" + err.message;
  }
}

async function savePreferences() {
  const body = {
    institutions: parseInstitutions($("#prefInstitutions").value),
    conferences: $("#prefConferences").value.split("\n").map((x) => x.trim()).filter(Boolean),
    arxiv_window_days: Number($("#prefWindow").value),
    target_stock: Number($("#prefTarget").value),
    low_watermark: Number($("#prefLow").value),
    auto_llm_calls_per_day: Number($("#prefLlm").value),
    allow_no_pdf: $("#prefNoPdf").checked,
    prefer_conference: $("#prefPreferConf").checked,
  };
  $("#prefStatus").textContent = "保存中…";
  try {
    const data = await api.savePreferences(body);
    state.preferences = data;
    renderInventory(data.inventory);
    $("#prefStatus").textContent = "已保存，下一次补货/推荐生效";
    emit("render");
  } catch (err) {
    $("#prefStatus").textContent = "保存失败：" + err.message;
  }
}

function renderImportTopics() {
  const box = $("#impTopics");
  if (!box) return;
  box.innerHTML = "";
  state.directions.forEach((d) => {
    const label = document.createElement("label");
    label.className = "imp-topic";
    label.innerHTML = `<input type="checkbox" value="${escapeHtml(d.key)}"> ${escapeHtml(d.label)}`;
    box.appendChild(label);
  });
}

async function importConferencePaper() {
  const topics = [...document.querySelectorAll("#impTopics input:checked")].map((x) => x.value);
  const body = {
    title: $("#impTitle").value.trim(),
    abstract: $("#impAbstract").value.trim(),
    authors: $("#impAuthors").value.trim(),
    affiliations: $("#impAffs").value.trim(),
    venue: $("#impVenue").value.trim(),
    year: $("#impYear").value.trim(),
    url: $("#impUrl").value.trim(),
    topics,
  };
  $("#impStatus").textContent = "导入中…";
  try {
    const data = await api.importConference(body);
    $("#impStatus").textContent = `已导入 ${data.record.id}；库存 ${data.inventory.available} 篇`;
    renderInventory(data.inventory);
    emit("render");
  } catch (err) {
    $("#impStatus").textContent = "导入失败：" + err.message;
  }
}

async function loadBackgrounds() {
  try {
    const data = await api.getBackgrounds();
    backgrounds = data.items || [];
  } catch {
    backgrounds = [];
  }
  renderBackgrounds();
}

function renderBackgrounds() {
  const box = $("#bgGrid");
  if (!box) return;
  box.innerHTML = "";
  const app = (state.config && state.config.appearance) || {};
  backgrounds.forEach((b) => {
    const el = document.createElement("div");
    el.className = "bg-item" + (app.home_bg === b.url ? " is-home" : "") + (app.page_bg === b.url ? " is-page" : "");
    const badges = [];
    if (app.home_bg === b.url) badges.push("当前横幅");
    if (app.page_bg === b.url) badges.push("当前页面");
    if (b.builtin && !badges.length) badges.push("内置");
    el.innerHTML = `
      <div class="bg-thumb"><img src="${escapeHtml(b.url)}" alt=""></div>
      <div class="bg-meta"><span>${escapeHtml(b.name)}</span>${badges.length ? `<em>${badges.join(" · ")}</em>` : ""}</div>
      <div class="bg-actions">
        <button data-act="home">设为横幅</button>
        <button data-act="page">设为页面</button>
        ${b.builtin ? "" : '<button data-act="del" class="danger">删除</button>'}
      </div>`;
    el.querySelectorAll(".bg-actions button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const act = btn.dataset.act;
        if (act === "del") deleteBg(b);
        else setAppearance(act === "home" ? "home_bg" : "page_bg", b.url);
      });
    });
    box.appendChild(el);
  });
}

async function setAppearance(key, url) {
  const app = (state.config && state.config.appearance) || {};
  const next = { home_bg: app.home_bg || "", page_bg: app.page_bg || "" };
  next[key] = url;
  $("#bgStatus").textContent = "应用中…";
  try {
    const data = await api.saveConfig({ appearance: next });
    state.config = data;
    applyAppearance(data);
    renderBackgrounds();
    $("#bgStatus").textContent = key === "home_bg" ? "已设为首页横幅" : "已设为页面背景";
  } catch (err) {
    $("#bgStatus").textContent = "设置失败：" + err.message;
  }
}

async function deleteBg(bg) {
  if (!window.confirm("删除这张上传图片？")) return;
  try {
    await api.deleteBackground(bg.name);
    const app = (state.config && state.config.appearance) || {};
    const next = { home_bg: app.home_bg || "", page_bg: app.page_bg || "" };
    if (next.home_bg === bg.url) next.home_bg = "";
    if (next.page_bg === bg.url) next.page_bg = "";
    if (next.home_bg !== (app.home_bg || "") || next.page_bg !== (app.page_bg || "")) {
      const data = await api.saveConfig({ appearance: next });
      state.config = data;
      applyAppearance(data);
    }
    await loadBackgrounds();
    $("#bgStatus").textContent = "已删除";
  } catch (err) {
    $("#bgStatus").textContent = "删除失败：" + err.message;
  }
}

function uploadBg(file) {
  if (!file) return;
  if (!/image\/(jpeg|png|webp)/.test(file.type)) {
    $("#bgStatus").textContent = "只支持 JPG / PNG / WebP";
    return;
  }
  if (file.size > 8 * 1024 * 1024) {
    $("#bgStatus").textContent = "图片需小于 8MB";
    return;
  }
  const reader = new FileReader();
  reader.onload = async () => {
    $("#bgStatus").textContent = "上传中…";
    try {
      await api.uploadBackground(reader.result);
      await loadBackgrounds();
      $("#bgStatus").textContent = "上传成功，选择设为横幅或页面背景";
    } catch (err) {
      $("#bgStatus").textContent = "上传失败：" + err.message;
    }
  };
  reader.readAsDataURL(file);
}

function renderLogo() {
  const logo = (state.config && state.config.appearance && state.config.appearance.logo) || "/assets/banners/logo.svg";
  const preview = $("#logoPreview");
  if (preview) preview.src = logo;
}

function uploadLogo(file) {
  if (!file) return;
  if (!/image\/(png|jpeg|webp|svg\+xml)/.test(file.type)) {
    $("#bgStatus").textContent = "Logo 仅支持 PNG / JPG / WebP / SVG";
    return;
  }
  if (file.size > 4 * 1024 * 1024) {
    $("#bgStatus").textContent = "Logo 需小于 4MB";
    return;
  }
  const reader = new FileReader();
  reader.onload = async () => {
    $("#bgStatus").textContent = "上传 Logo…";
    try {
      const up = await api.uploadLogo(reader.result);
      const app = (state.config && state.config.appearance) || {};
      const old = app.logo || "";
      const data = await api.saveConfig({ appearance: { home_bg: app.home_bg || "", page_bg: app.page_bg || "", logo: up.url } });
      state.config = data;
      applyAppearance(data);
      renderLogo();
      if (old.startsWith("/backgrounds/logo-")) {
        api.deleteBackground(old.split("/").pop()).catch(() => {});
      }
      $("#bgStatus").textContent = "Logo 已更新";
    } catch (err) {
      $("#bgStatus").textContent = "Logo 上传失败：" + err.message;
    }
  };
  reader.readAsDataURL(file);
}

export async function render(section = "llm") {
  showSection(section);
  await loadConfig();
  draft = state.directions.map((d) => ({ ...d, queries: [...(d.queries || [])] }));
  renderTopics();
  renderImportTopics();
  renderLogo();
  await loadPreferences();
  await loadBackgrounds();
}

export function init() {
  document.querySelectorAll("#settingsNav button").forEach((b) => {
    b.addEventListener("click", () => showSection(b.dataset.section));
  });
  $("#cfgSave").addEventListener("click", saveLLM);
  $("#addTopicBtn").addEventListener("click", addTopic);
  $("#saveTopicsBtn").addEventListener("click", saveTopics);
  $("#prefSave").addEventListener("click", savePreferences);
  $("#importConfBtn").addEventListener("click", importConferencePaper);
  $("#bgFile").addEventListener("change", (e) => {
    uploadBg(e.target.files && e.target.files[0]);
    e.target.value = "";
  });
  $("#logoFile").addEventListener("change", (e) => {
    uploadLogo(e.target.files && e.target.files[0]);
    e.target.value = "";
  });
}
