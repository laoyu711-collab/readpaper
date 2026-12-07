/* readpaper · API client */
async function request(url, options = {}) {
  const res = await fetch(url, options);
  let data = null;
  try { data = await res.json(); } catch { /* non-json */ }
  if (!res.ok) throw new Error((data && data.error) || res.statusText || `HTTP ${res.status}`);
  return data;
}

export const getPapers = () => request("/api/papers");
export const getTopics = () => request("/api/topics");
export const getConfig = () => request("/api/config");
export const saveConfig = (body) => request("/api/config", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});
export const saveTopics = (body) => request("/api/topics", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});
export const getSummary = (id) => request("/api/summary?id=" + encodeURIComponent(id));
export const saveSummary = (id, content) => request("/api/summary", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id, content }),
});
export const getChat = (id) => request("/api/chat?id=" + encodeURIComponent(id));
export const saveChat = (id, messages) => request("/api/chat", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id, messages }),
});
export const clearChat = (id) => request("/api/chat?id=" + encodeURIComponent(id), { method: "DELETE" });
export const getBackgrounds = () => request("/api/backgrounds");
export const uploadBackground = (data) => request("/api/backgrounds", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ data }),
});
export const deleteBackground = (name) => request("/api/backgrounds?name=" + encodeURIComponent(name), { method: "DELETE" });
export const uploadLogo = (data) => request("/api/logo", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ data }),
});
export const getPushStatus = () => request("/api/push/status");
export const startPush = (date) => request("/api/push/start", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(date ? { date } : {}),
});
export const getPreferences = () => request("/api/preferences");
export const savePreferences = (body) => request("/api/preferences", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});
export const importConference = (body) => request("/api/conference/import", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});
export const uploadPaperPdf = (body) => request("/api/paper/pdf", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});
export const getConferenceMeta = () => request("/api/conferences/meta");
export const getConferences = (params = {}) => {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== "" && v != null) qs.set(k, v); });
  return request("/api/conferences?" + qs.toString());
};
export const translateConference = (id) => request("/api/conferences/translate", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }),
});
export const importConferenceIndex = (id) => request("/api/conferences/import", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }),
});
export const startConferenceBuild = () => request("/api/conferences/build", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
});
export const getConferenceBuildStatus = () => request("/api/conferences/build/status");
export const llm = (body) => request("/api/translate", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});
