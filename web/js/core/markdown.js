/* readpaper · minimal Markdown renderer (safe: source is HTML-escaped first) */
import { escapeHtml } from "./utils.js";

function escapeAttr(s) {
  return String(s).replace(/"/g, "&quot;").replace(/</g, "&lt;");
}

function inline(s) {
  const codes = [];
  let out = escapeHtml(s);
  out = out.replace(/`([^`]+)`/g, (_, code) => {
    codes.push(`<code>${code}</code>`);
    return `\u0000${codes.length - 1}\u0000`;
  });
  out = out.replace(/!\[([^\]]*)\]\((https?:\/\/[^\s)]+)\)/g, '<img alt="$1" src="$2" loading="lazy">');
  out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/~~([^~]+)~~/g, "<del>$1</del>");
  out = out.replace(/(^|[\s(（])\*([^*\n]+)\*(?=[\s).,，。；;]|$)/g, "$1<em>$2</em>");
  out = out.replace(/\u0000(\d+)\u0000/g, (_, i) => codes[Number(i)] || "");
  return out;
}

function splitRow(line) {
  let s = line.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|")) s = s.slice(0, -1);
  return s.split("|").map((c) => c.trim());
}

export function renderMarkdown(src) {
  const text = (src || "").replace(/\r\n?/g, "\n");
  const lines = text.split("\n");
  let html = "";
  let i = 0;
  let para = [];
  let list = null;

  const flushPara = () => {
    if (para.length) {
      html += `<p>${inline(para.join(" "))}</p>`;
      para = [];
    }
  };
  const flushList = () => {
    if (list) {
      html += `<${list.type}>${list.items.map((it) => `<li>${inline(it)}</li>`).join("")}</${list.type}>`;
      list = null;
    }
  };
  const close = () => {
    flushPara();
    flushList();
  };

  while (i < lines.length) {
    const line = lines[i];
    if (line.trim() === "") {
      close();
      i += 1;
      continue;
    }

    const fence = line.match(/^\s*```([^`\s]*)\s*$/);
    if (fence) {
      close();
      const code = [];
      i += 1;
      while (i < lines.length && !/^\s*```/.test(lines[i])) {
        code.push(lines[i]);
        i += 1;
      }
      i += 1;
      const lang = fence[1] ? ` class="language-${escapeAttr(fence[1])}"` : "";
      html += `<pre><code${lang}>${escapeHtml(code.join("\n"))}</code></pre>`;
      continue;
    }

    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) {
      close();
      const level = h[1].length;
      html += `<h${level}>${inline(h[2])}</h${level}>`;
      i += 1;
      continue;
    }

    if (/^\s*((\*\s*){3,}|(-\s*){3,}|(_\s*){3,})$/.test(line)) {
      close();
      html += "<hr>";
      i += 1;
      continue;
    }

    const quote = line.match(/^\s*>\s?(.*)$/);
    if (quote) {
      close();
      html += `<blockquote>${inline(quote[1])}</blockquote>`;
      i += 1;
      continue;
    }

    const item = line.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
    if (item) {
      flushPara();
      const type = /\d/.test(item[1]) ? "ol" : "ul";
      if (list && list.type !== type) flushList();
      if (!list) list = { type, items: [] };
      list.items.push(item[2]);
      i += 1;
      continue;
    }

    // GFM table: header | separator
    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1])) {
      close();
      const headers = splitRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim() !== "") {
        rows.push(splitRow(lines[i]));
        i += 1;
      }
      html += `<table><thead><tr>${headers.map((x) => `<th>${inline(x)}</th>`).join("")}</tr></thead><tbody>`;
      rows.forEach((row) => {
        html += `<tr>${row.map((x) => `<td>${inline(x)}</td>`).join("")}</tr>`;
      });
      html += "</tbody></table>";
      continue;
    }

    flushList();
    para.push(line.trim());
    i += 1;
  }
  close();
  return html;
}
