/* Ragdesk web UI — plain JS, no build step. */
const $ = (s) => document.querySelector(s);
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : v; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
};

const ICON_DOC = '<svg viewBox="0 0 24 24"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/></svg>';
const ICON_SEND = '<svg viewBox="0 0 24 24"><path d="M12 19V5M6 11l6-6 6 6"/></svg>';
const ICON_STOP = '<svg viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>';

const state = { history: [], length: "medium", image: null, busy: false, controller: null, openColls: new Set(JSON.parse(store.get("openColls", "[]"))) };
let password = store.get("appPassword", "");

/* ---------- API */
async function api(path, opts = {}) {
  opts.headers = Object.assign({}, opts.headers, password ? { "X-App-Password": password } : {});
  const r = await fetch(path, opts);
  if (r.status === 401) { showGate(); throw new Error("password required"); }
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch {} throw new Error(m); }
  return r;
}

/* ---------- theme */
function applyTheme(t) { if (t) document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme; }
applyTheme(store.get("theme", ""));
function markTheme() { const t = store.get("theme", ""); [...$("#themeSeg").children].forEach((b) => b.classList.toggle("on", b.dataset.t === t)); }
$("#themeSeg").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; applyTheme(b.dataset.t); store.set("theme", b.dataset.t); markTheme(); };
markTheme();

/* ---------- suggestions */
const SUGGESTIONS = ["Summarise the main ideas", "What are the key definitions?", "Compare the main approaches in a table", "What limitations are mentioned?"];
$("#suggestions").innerHTML = SUGGESTIONS.map((s) => `<button type="button">${esc(s)}</button>`).join("");

/* ---------- sidebar (mobile) */
const app = $("#app");
$("#openSidebar").onclick = () => app.classList.add("side-open");
$("#closeSidebar").onclick = $("#scrim").onclick = () => app.classList.remove("side-open");

/* ---------- status */
async function refreshStatus() {
  try {
    const s = await (await api("/api/status")).json();
    const llm = s.llm;
    if (s.app) {
      document.title = s.app.name; $(".brand-name").textContent = s.app.name;
      document.querySelectorAll(".mark").forEach((m) => (m.textContent = (s.app.name || "R").trim()[0].toUpperCase()));
      if (s.app.tagline) $("#heroSub").textContent = s.app.tagline + " — answers come only from your documents, with a citation for every claim.";
    }
    $("#modelName").textContent = llm.model + (llm.vision ? " · vision" : "");
    $("#modelPill").className = "model-pill " + (llm.online ? "ok" : "bad");
    $("#modelPill").title = llm.online ? "Language model online" : "Language model offline: " + (llm.error || "");
    $("#statusBox").className = "status " + (llm.online ? "ok" : "bad");
    $("#statusText").textContent = `${s.index.documents} documents · ${s.index.chunks.toLocaleString()} passages`;
    state.ocr = s.ocr; state.vision = llm.vision;
  } catch (e) {
    $("#statusBox").className = "status bad"; $("#statusText").textContent = "Server unreachable";
  }
}

/* ---------- library */
let docsCache = [];
async function refreshLibrary() {
  const d = await (await api("/api/documents")).json();
  docsCache = d.documents;
  const scope = $("#scope"), cur = scope.value;
  scope.innerHTML = '<option value="All">All collections</option>' + d.collections.map((c) => `<option>${esc(c)}</option>`).join("");
  scope.value = d.collections.includes(cur) ? cur : (d.collections.includes(store.get("scope")) ? store.get("scope") : "All");
  $("#collectionList").innerHTML = d.collections.map((c) => `<option value="${esc(c)}">`).join("");
  $("#docCount").textContent = d.documents.length;
  renderLibrary();
  renderJobs(d.jobs);
}

function renderLibrary() {
  const q = $("#docSearch").value.trim().toLowerCase();
  const lib = $("#library"); lib.innerHTML = "";
  const groups = {};
  for (const doc of docsCache) {
    if (q && !(doc.name + " " + doc.folder + " " + doc.collection).toLowerCase().includes(q)) continue;
    (groups[doc.collection] ||= []).push(doc);
  }
  const names = Object.keys(groups);
  if (!names.length) { lib.appendChild(el("div", "empty-lib", docsCache.length ? "No matches." : "No documents yet — add some above.")); return; }
  for (const name of names) {
    const g = el("div", "coll" + (state.openColls.has(name) || q ? " open" : ""));
    const head = el("button", "coll-head", `<svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg><span>${esc(name)}</span><span class="n">${groups[name].length}</span>`);
    head.onclick = () => { g.classList.toggle("open"); g.classList.contains("open") ? state.openColls.add(name) : state.openColls.delete(name); store.set("openColls", JSON.stringify([...state.openColls])); };
    const list = el("div", "coll-docs");
    for (const doc of groups[name]) {
      const row = el("div", "doc", `${ICON_DOC}<span class="name" title="${esc(doc.file)}">${esc(doc.name)}</span><span class="meta">${doc.pages}p</span>`);
      const del = el("button", "icon-btn del", "✕"); del.title = "Remove from library";
      del.onclick = async () => {
        if (!confirm(`Remove "${doc.name}" from the library?`)) return;
        await api("/api/documents?file=" + encodeURIComponent(doc.file), { method: "DELETE" });
        refreshLibrary(); refreshStatus();
      };
      row.appendChild(del); list.appendChild(row);
    }
    g.append(head, list); lib.appendChild(g);
  }
}
$("#docSearch").oninput = renderLibrary;
$("#scope").onchange = () => store.set("scope", $("#scope").value);

/* ---------- uploads */
const activeJobs = new Map();
function renderJobs(serverJobs = []) {
  for (const j of serverJobs) if (!activeJobs.has(j.id) && j.status !== "done") activeJobs.set(j.id, j);
  const box = $("#jobs"); box.innerHTML = "";
  for (const j of activeJobs.values()) {
    const pct = j.total ? Math.round((j.done / j.total) * 100) : 0;
    const label = j.status === "done" ? `Added ${j.added_chunks} chunks` : j.status === "queued" ? "Waiting…" : `Processing ${j.done}/${j.total}`;
    const card = el("div", "job", `<div class="job-top"><b>${esc(j.collection)}</b><span class="muted">${label}</span></div>
      <div class="job-file">${esc(j.current || (j.status === "done" ? "Done" : ""))}</div><div class="bar"><i style="width:${j.status === "done" ? 100 : pct}%"></i></div>
      ${j.errors?.length ? `<div class="job-err">${j.errors.length} file(s) skipped: ${esc(j.errors.slice(0, 2).map((e) => e.file + " — " + e.error).join("; "))}</div>` : ""}`);
    box.appendChild(card);
  }
}
async function pollJob(id) {
  for (;;) {
    const j = await (await api("/api/jobs/" + id)).json();
    activeJobs.set(id, j); renderJobs();
    if (j.status === "done") { refreshLibrary(); refreshStatus(); refreshSources(); setTimeout(() => { activeJobs.delete(id); renderJobs(); }, j.errors.length ? 15000 : 5000); return; }
    await new Promise((r) => setTimeout(r, 1500));
  }
}
async function upload(files) {
  if (!files.length) return;
  const fd = new FormData();
  for (const f of files) fd.append("files", f);
  const coll = $("#uploadCollection").value.trim() || ($("#scope").value !== "All" ? $("#scope").value : "General");
  fd.append("collection", coll);
  const tmpId = "up" + Date.now();
  activeJobs.set(tmpId, { id: tmpId, collection: coll, total: files.length, done: 0, status: "queued", current: `Uploading ${files.length} file(s)…`, errors: [] });
  renderJobs();
  try {
    const j = await (await api("/api/documents", { method: "POST", body: fd })).json();
    activeJobs.delete(tmpId); activeJobs.set(j.id, j); pollJob(j.id);
  } catch (e) {
    activeJobs.set(tmpId, { ...activeJobs.get(tmpId), status: "done", current: "", errors: [{ file: "upload", error: e.message }], added_chunks: 0 });
    renderJobs(); setTimeout(() => { activeJobs.delete(tmpId); renderJobs(); }, 15000);
  }
}
const dz = $("#dropzone");
$("#fileInput").onchange = (e) => { upload([...e.target.files]); e.target.value = ""; };
["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
dz.addEventListener("drop", (e) => upload([...e.dataTransfer.files]));

/* ---------- website sources */
async function refreshSources() {
  try {
    const d = await (await api("/api/sources")).json();
    const box = $("#sourceList"); box.innerHTML = "";
    for (const s of d.sources) {
      const synced = s.last_synced ? new Date(s.last_synced * 1000).toLocaleString() : "never";
      const row = el("div", "source-row",
        `<div class="source-main"><b>${esc(s.collection)}</b><span class="muted" title="${esc(s.start_url)}">${esc(s.start_url)}</span><span class="muted">${s.pages} page(s) · synced ${synced}</span></div>`);
      const sync = el("button", "icon-btn", "⟳"); sync.title = "Re-sync now";
      sync.onclick = async () => { sync.disabled = true; try { const j = await (await api(`/api/sources/${s.id}/sync`, { method: "POST" })).json(); activeJobs.set(j.id, j); renderJobs(); pollJob(j.id); } finally { sync.disabled = false; } };
      const del = el("button", "icon-btn del", "✕"); del.title = "Stop tracking this site";
      del.onclick = async () => { if (!confirm(`Stop tracking ${s.start_url}? Already-ingested pages stay in the library.`)) return; await api(`/api/sources/${s.id}`, { method: "DELETE" }); refreshSources(); };
      row.append(sync, del); box.appendChild(row);
    }
  } catch {}
}
$("#sourceForm").onsubmit = async (e) => {
  e.preventDefault();
  const url = $("#sourceUrl").value.trim();
  const collection = $("#sourceCollection").value.trim() || "General";
  const maxPages = +$("#sourceMaxPages").value || 300;
  if (!url) return;
  const tmpId = "src" + Date.now();
  activeJobs.set(tmpId, { id: tmpId, collection, total: 0, done: 0, status: "queued", current: `Crawling ${url}…`, errors: [] });
  renderJobs();
  try {
    const j = await (await api("/api/sources", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url, collection, max_pages: maxPages }) })).json();
    activeJobs.delete(tmpId); activeJobs.set(j.id, j); pollJob(j.id);
    $("#sourceUrl").value = ""; refreshSources();
  } catch (err) {
    activeJobs.set(tmpId, { ...activeJobs.get(tmpId), status: "done", current: "", errors: [{ file: url, error: err.message }] });
    renderJobs(); setTimeout(() => { activeJobs.delete(tmpId); renderJobs(); }, 15000);
  }
};

/* ---------- image attachment */
function setImage(file) {
  if (!file || !file.type.startsWith("image/")) return;
  const img = new Image(), reader = new FileReader();
  reader.onload = () => {
    img.onload = () => {   // downscale big phone photos before sending
      const max = 1800, s = Math.min(1, max / Math.max(img.width, img.height));
      const c = document.createElement("canvas"); c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      state.image = c.toDataURL("image/jpeg", 0.88);
      $("#attachPreview").src = state.image; $("#attachment").classList.remove("hidden");
    };
    img.src = reader.result;
  };
  reader.readAsDataURL(file);
}
function clearImage() { state.image = null; $("#attachment").classList.add("hidden"); }
$("#attachBtn").onclick = () => $("#imageInput").click();
$("#imageInput").onchange = (e) => { setImage(e.target.files[0]); e.target.value = ""; };
$("#removeAttach").onclick = clearImage;
document.addEventListener("paste", (e) => { const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith("image/")); if (f) { e.preventDefault(); setImage(f); } });

/* ---------- composer */
const ta = $("#question");
const autosize = () => { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 200) + "px"; };
ta.addEventListener("input", autosize);
ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); } });
$("#length").onclick = (e) => {
  const b = e.target.closest("button"); if (!b) return;
  state.length = b.dataset.v; store.set("length", state.length);
  [...$("#length").children].forEach((x) => x.classList.toggle("on", x === b));
};
(() => { const l = store.get("length", "medium"); const b = $(`#length [data-v="${l}"]`); if (b) b.click(); })();
$("#suggestions").onclick = (e) => { const b = e.target.closest("button"); if (b) { ta.value = b.textContent; autosize(); $("#composer").requestSubmit(); } };
$("#newChat").onclick = () => {
  if (state.busy) state.controller?.abort();
  state.history = []; $("#thread").innerHTML = ""; $("#thread").appendChild(emptyEl); ta.focus(); app.classList.remove("side-open");
};
const emptyEl = $("#empty");

/* ---------- rendering */
marked.setOptions({ gfm: true, breaks: false });
function renderAnswer(md, sources) {
  const n = sources.length;
  // turn [1] / [1, 2] / [1][3] into clickable chips; drop numbers that are not real sources
  md = md.replace(/\[(\d+(?:\s*[,–-]\s*\d+)*)\](?!\()/g, (m, inner) => {
    const nums = inner.split(/\s*[,–-]\s*/).map(Number).filter((x) => x >= 1 && x <= n);
    return nums.length ? nums.map((x) => `<button class="cite" data-n="${x}">${x}</button>`).join("") : "";
  });
  return DOMPurify.sanitize(marked.parse(md), { ADD_ATTR: ["data-n"] });
}
function scrollDown(force) {
  const m = $("#messages");
  if (force || m.scrollHeight - m.scrollTop - m.clientHeight < 160) m.scrollTop = m.scrollHeight;
}
function openSource(s) {
  $("#sourceTitle").textContent = `[${s.n}] ${s.name}`;
  $("#sourceMeta").textContent = `${s.collection}${s.folder ? " / " + s.folder : ""} · page ${s.page}${s.method === "ocr" ? " · OCR" : ""} · match ${Math.round(s.score * 100)}%`;
  $("#sourceBody").textContent = s.text + (s.text.length >= 700 ? "…" : "");
  $("#sourceDrawer").classList.add("open");
}
$("#closeSource").onclick = () => $("#sourceDrawer").classList.remove("open");

function addUser(text, image) {
  emptyEl.remove();
  const row = el("div", "msg user"), b = el("div", "bubble-user");
  if (image) { const i = el("img"); i.src = image; b.appendChild(i); }
  if (text) b.appendChild(document.createTextNode(text));
  row.appendChild(b); $("#thread").appendChild(row); scrollDown(true);
}
function addBot() {
  const row = el("div", "msg bot");
  const body = el("div", "bot-body");
  const note = el("div"), ans = el("div", "answer", '<div class="typing"><i></i><i></i><i></i></div>'), srcs = el("div", "sources"), acts = el("div", "actions hidden");
  body.append(note, ans, srcs, acts); row.appendChild(body); $("#thread").appendChild(row); scrollDown(true);
  return { note, ans, srcs, acts };
}

/* ---------- send */
$("#composer").onsubmit = async (e) => {
  e.preventDefault();
  if (state.busy) { state.controller?.abort(); return; }
  const question = ta.value.trim(), image = state.image;
  if (!question && !image) return;
  ta.value = ""; autosize(); clearImage(); app.classList.remove("side-open");
  addUser(question, image);
  const ui = addBot();
  setBusy(true);
  let text = "", sources = [], got = false;
  try {
    state.controller = new AbortController();
    const r = await api("/api/chat", {
      method: "POST", signal: state.controller.signal, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, image, collection: $("#scope").value, length: state.length, history: state.history }),
    });
    const reader = r.body.getReader(), dec = new TextDecoder();
    let buf = "", pending = false;
    const paint = () => { pending = false; ui.ans.innerHTML = renderAnswer(text, sources) || '<div class="typing"><i></i><i></i><i></i></div>'; scrollDown(); };
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const line = buf.slice(0, i).trim(); buf = buf.slice(i + 2);
        if (!line.startsWith("data:")) continue;
        const ev = JSON.parse(line.slice(5));
        if (ev.type === "image_text") {
          ui.note.className = "ocr-note";
          ui.note.innerHTML = ev.text ? `<b>Read from image:</b> ${esc(ev.text.slice(0, 400))}${ev.text.length > 400 ? "…" : ""}` : esc(ev.note || "");
        } else if (ev.type === "sources") {
          sources = ev.sources;
          ui.srcs.innerHTML = "";
          for (const s of sources) {
            const chip = el("button", "src", `<b>${s.n}</b><span class="nm">${esc(s.name)}</span><span class="pg">p${s.page}</span>`);
            chip.title = `${s.collection}${s.folder ? " / " + s.folder : ""} — relevance ${s.score}`;
            chip.onclick = () => openSource(s); ui.srcs.appendChild(chip);
          }
          if (!sources.length) ui.srcs.innerHTML = '<span class="muted" style="font-size:13px">No matching sources found.</span>';
        } else if (ev.type === "token") {
          text += ev.text; got = true;
          if (!pending) { pending = true; requestAnimationFrame(paint); }
        } else if (ev.type === "error") {
          ui.ans.innerHTML = (text ? renderAnswer(text, sources) : "") + `<div class="err-box">${esc(ev.message)}</div>`;
        }
      }
    }
    if (got) paint();
  } catch (err) {
    if (err.name === "AbortError") { ui.ans.innerHTML = (text ? renderAnswer(text, sources) : "") + '<div class="muted" style="font-size:13px">Stopped.</div>'; }
    else ui.ans.innerHTML = `<div class="err-box">${esc(err.message)}</div>`;
  } finally {
    setBusy(false);
    ui.ans.onclick = (ev) => { const c = ev.target.closest(".cite"); if (c) { const s = sources[+c.dataset.n - 1]; if (s) openSource(s); } };
    if (text) {
      state.history.push({ role: "user", content: question || "(question from image)" }, { role: "assistant", content: text });
      state.history = state.history.slice(-8);
      ui.acts.classList.remove("hidden");
      const copy = el("button", "icon-btn", '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>');
      copy.title = "Copy answer"; copy.onclick = () => navigator.clipboard?.writeText(text);
      ui.acts.appendChild(copy);
    }
    ta.focus();
  }
};
function setBusy(b) {
  state.busy = b;
  const s = $("#sendBtn"); s.classList.toggle("stop", b); s.innerHTML = b ? ICON_STOP : ICON_SEND; s.setAttribute("aria-label", b ? "Stop" : "Send");
}

/* ---------- settings */
const PRESETS = {
  ollama: { LLM_BASE_URL: "http://localhost:11434/v1", LLM_MODEL: "qwen3:8b" },
  kaggle: { LLM_BASE_URL: "https://<your-tunnel>.trycloudflare.com/v1", LLM_MODEL: "ragdesk-llm", LLM_EXTRA_BODY: '{"chat_template_kwargs": {"enable_thinking": false}}' },
  openai: { LLM_BASE_URL: "https://api.openai.com/v1", LLM_MODEL: "gpt-4o-mini" },
  openrouter: { LLM_BASE_URL: "https://openrouter.ai/api/v1", LLM_MODEL: "" },
  groq: { LLM_BASE_URL: "https://api.groq.com/openai/v1", LLM_MODEL: "" },
};
const sf = $("#settingsForm");
const field = (n) => sf.elements[n];
function showTab(name) {
  [...$("#tabs").children].forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
  sf.querySelectorAll("[data-pane]").forEach((p) => (p.hidden = p.dataset.pane !== name));
}
$("#tabs").onclick = (e) => { const b = e.target.closest("button"); if (b) showTab(b.dataset.tab); };
const syncOutputs = () => { $("#tempOut").textContent = (+field("LLM_TEMPERATURE").value).toFixed(2); $("#topkOut").textContent = field("TOP_K").value; };
field("LLM_TEMPERATURE").oninput = field("TOP_K").oninput = syncOutputs;

async function openSettings(tab = "model") {
  try {
    const s = await (await api("/api/settings")).json();
    for (const [k, v] of Object.entries(s)) {
      const f = field(k); if (!f) continue;
      if (f.type === "checkbox") f.checked = !!v; else f.value = v ?? "";
    }
    $("#keyState").textContent = s.has_api_key ? "· saved" : "";
    syncOutputs(); markTheme();
    $("#testResult").textContent = ""; $("#saveMsg").innerHTML = "Model and app settings are saved to <code>.env</code> on the server.";
    showTab(tab); $("#settings").classList.remove("hidden");
  } catch (e) { alert("Could not load settings: " + e.message); }
}
const closeSettings = () => $("#settings").classList.add("hidden");
$("#openSettings").onclick = () => { app.classList.remove("side-open"); openSettings(); };
$("#modelPill").onclick = () => openSettings("model");
$("#closeSettings").onclick = $("#cancelSettings").onclick = closeSettings;
$("#settings").onclick = (e) => { if (e.target.id === "settings") closeSettings(); };
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("#settings").classList.contains("hidden")) closeSettings(); else $("#sourceDrawer").classList.remove("open");
});
$("#presets").onclick = (e) => {
  const b = e.target.closest("button"); if (!b) return;
  const p = PRESETS[b.dataset.p];
  field("LLM_BASE_URL").value = p.LLM_BASE_URL; field("LLM_MODEL").value = p.LLM_MODEL;
  field("LLM_EXTRA_BODY").value = p.LLM_EXTRA_BODY || "";
  (b.dataset.p === "kaggle" ? field("LLM_BASE_URL") : field("LLM_MODEL")).focus();
};
function formValues() {
  const out = {};
  for (const f of sf.elements) {
    if (!f.name) continue;
    out[f.name] = f.type === "checkbox" ? f.checked : f.value;
  }
  return out;
}
async function saveSettings() {
  const r = await api("/api/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(formValues()) });
  field("LLM_API_KEY").value = "";
  const s = await r.json(); $("#keyState").textContent = s.has_api_key ? "· saved" : "";
  return s;
}
$("#fetchModels").onclick = async () => {
  const b = $("#fetchModels"); b.textContent = "Loading…";
  try {
    await saveSettings();
    const d = await (await api("/api/models")).json();
    $("#modelList").innerHTML = d.models.map((m) => `<option value="${esc(m)}">`).join("");
    b.textContent = d.models.length ? `${d.models.length} found` : "None found";
    if (d.models.length && !field("LLM_MODEL").value) field("LLM_MODEL").value = d.models[0];
  } catch (e) { b.textContent = "Failed"; }
  setTimeout(() => (b.textContent = "Fetch list"), 2500);
};
$("#testConn").onclick = async () => {
  const out = $("#testResult"); out.className = "muted"; out.textContent = "Testing…";
  try {
    await saveSettings();
    const s = await (await api("/api/status")).json();
    out.className = s.llm.online ? "ok-text" : "bad-text";
    out.textContent = s.llm.online ? "Connected" : "Not reachable: " + (s.llm.error || "unknown error");
  } catch (e) { out.className = "bad-text"; out.textContent = e.message; }
};
sf.onsubmit = async (e) => {
  e.preventDefault();
  try { await saveSettings(); closeSettings(); refreshStatus(); }
  catch (err) { $("#saveMsg").innerHTML = `<span class="bad-text">${esc(err.message)}</span>`; }
};

/* ---------- password gate */
function showGate() { $("#gate").classList.remove("hidden"); $("#gatePass").focus(); }
$("#gateForm").onsubmit = async (e) => {
  e.preventDefault();
  password = $("#gatePass").value;
  const r = await fetch("/api/auth", { headers: { "X-App-Password": password } });
  if (r.ok) { store.set("appPassword", password); $("#gate").classList.add("hidden"); boot(); }
  else $("#gateErr").textContent = "Wrong password";
};

/* ---------- boot */
async function boot() {
  try { await refreshStatus(); await refreshLibrary(); await refreshSources(); } catch {}
}
boot();
setInterval(refreshStatus, 30000);
