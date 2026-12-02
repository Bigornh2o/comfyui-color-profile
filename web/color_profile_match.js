// Color Profile Match — interface : aperçu avant/après en direct + création de profil
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const NODE = "ColorProfileMatch";
const PARAMS = ["profile", "strength", "tone", "color", "texture", "jpeg", "seed"];
const PANEL_H = 470;
const NEW_PROFILE_H = 190; // place en plus quand « Nouveau profil » est ouvert

const CSS = `
.cpm{--bg:#16171b;--card:#1f2026;--line:#2e3038;--txt:#e7e8ec;--mut:#8b8e99;--acc:#7c8cff;
  font:12px/1.4 Inter,system-ui,sans-serif;color:var(--txt);background:var(--bg);border:1px solid var(--line);
  border-radius:10px;padding:10px;box-sizing:border-box;display:flex;flex-direction:column;gap:8px;width:100%;height:100%}
.cpm *{box-sizing:border-box}
.cpm-head{display:flex;align-items:center;gap:8px}
.cpm-title{font-weight:600;letter-spacing:.2px}
.cpm-badge{font-size:10px;padding:2px 8px;border-radius:999px;background:#2a2d3a;color:var(--mut);white-space:nowrap}
.cpm-badge.on{background:rgba(124,140,255,.16);color:var(--acc)}
.cpm-seg{margin-left:auto;display:flex;background:var(--card);border:1px solid var(--line);border-radius:7px;padding:2px}
.cpm-seg button{all:unset;cursor:pointer;padding:3px 9px;border-radius:5px;color:var(--mut);font-size:11px}
.cpm-seg button.on{background:var(--acc);color:#fff}
.cpm-view{position:relative;flex:1;min-height:200px;border-radius:8px;overflow:hidden;background:
  repeating-conic-gradient(#1b1c21 0 25%,#202128 0 50%) 0 0/16px 16px;cursor:ew-resize;user-select:none;touch-action:none}
.cpm-view img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;
  -webkit-user-drag:none;user-select:none}
.cpm-range{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:ew-resize;z-index:2;
  -webkit-appearance:none;appearance:none;background:transparent}
.cpm-range::-webkit-slider-runnable-track{height:100%;background:transparent}
.cpm-range::-webkit-slider-thumb{-webkit-appearance:none;width:1px;height:100%;background:transparent}
.cpm-range::-moz-range-track{height:100%;background:transparent}
.cpm-range::-moz-range-thumb{width:1px;height:100%;border:0;background:transparent}
.cpm-view .after{clip-path:inset(0 0 0 var(--pos,50%))}
.cpm-handle{position:absolute;top:0;bottom:0;left:var(--pos,50%);width:2px;margin-left:-1px;background:#fff;
  box-shadow:0 0 6px rgba(0,0,0,.6);pointer-events:none}
.cpm-handle::after{content:"⟷";position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:26px;height:26px;
  border-radius:50%;background:#fff;color:#111;display:grid;place-items:center;font-size:13px;box-shadow:0 2px 8px rgba(0,0,0,.5)}
.cpm-lbl{position:absolute;top:8px;font-size:10px;padding:2px 7px;border-radius:5px;background:rgba(0,0,0,.55);
  color:#fff;pointer-events:none;letter-spacing:.3px}
.cpm-lbl.l{left:8px}.cpm-lbl.r{right:8px}
.cpm-empty{position:absolute;inset:0;display:grid;place-items:center;text-align:center;color:var(--mut);padding:20px}
.cpm-spin{position:absolute;right:8px;bottom:8px;width:14px;height:14px;border:2px solid rgba(255,255,255,.25);
  border-top-color:#fff;border-radius:50%;animation:cpmspin .7s linear infinite;display:none}
.cpm.loading .cpm-spin{display:block}
@keyframes cpmspin{to{transform:rotate(360deg)}}
.cpm-hint{color:var(--mut);font-size:10px;text-align:center}
.cpm-new{background:var(--card);border:1px solid var(--line);border-radius:8px}
.cpm-new summary{cursor:pointer;padding:7px 10px;font-weight:600;list-style:none}
.cpm-new summary::-webkit-details-marker{display:none}
.cpm-new[open] summary{border-bottom:1px solid var(--line)}
.cpm-newbody{padding:8px;display:flex;flex-direction:column;gap:6px}
.cpm-drop{border:1.5px dashed var(--line);border-radius:7px;padding:10px;text-align:center;color:var(--mut);cursor:pointer;transition:.15s}
.cpm-drop.hov{border-color:var(--acc);color:var(--acc);background:rgba(124,140,255,.06)}
.cpm-thumbs{display:flex;gap:4px;flex-wrap:wrap}
.cpm-thumbs .th{position:relative;width:34px;height:34px;cursor:pointer}
.cpm-thumbs img{width:34px;height:34px;object-fit:cover;border-radius:4px;display:block}
.cpm-thumbs .th::after{content:"×";position:absolute;inset:0;display:none;place-items:center;border-radius:4px;
  background:rgba(0,0,0,.6);color:#fff;font-size:16px}
.cpm-thumbs .th:hover::after{display:grid}
.cpm-row{display:flex;gap:6px}
.cpm-row input{flex:1;min-width:0;background:var(--bg);border:1px solid var(--line);border-radius:6px;color:var(--txt);padding:5px 8px;outline:none}
.cpm-row input:focus{border-color:var(--acc)}
.cpm-row button{all:unset;cursor:pointer;background:var(--acc);color:#fff;border-radius:6px;padding:5px 12px;font-weight:600}
.cpm-row button[disabled]{opacity:.4;cursor:default}
.cpm-msg{font-size:11px;min-height:14px}
.cpm-msg.ok{color:#6fdc9c}.cpm-msg.err{color:#ff7b7b}
.cpm-upd{display:flex;align-items:center;gap:8px;min-height:22px}
.cpm-upd button{all:unset;cursor:pointer;font-size:11px;color:var(--mut);border:1px solid var(--line);border-radius:6px;padding:3px 9px}
.cpm-upd button:hover{color:var(--txt);border-color:var(--acc)}
.cpm-upd button[disabled]{opacity:.4;cursor:default}
.cpm-upd span{font-size:11px;color:var(--mut)}.cpm-upd span.ok{color:#6fdc9c}.cpm-upd span.err{color:#ff7b7b}
`;

function injectCSS() {
  if (document.getElementById("cpm-css")) return;
  const s = document.createElement("style");
  s.id = "cpm-css";
  s.textContent = CSS;
  document.head.appendChild(s);
}

function buildPanel(node) {
  const el = document.createElement("div");
  el.className = "cpm";
  el.innerHTML = `
    <div class="cpm-head">
      <span class="cpm-title">Aperçu</span>
      <span class="cpm-badge">—</span>
      <div class="cpm-seg"><button data-v="full" class="on">Image</button><button data-v="zoom">Zoom 100 %</button></div>
    </div>
    <div class="cpm-view">
      <img class="before" draggable="false"><img class="after" draggable="false">
      <input class="cpm-range" type="range" min="0" max="100" step="0.1" value="50">
      <div class="cpm-handle"></div>
      <span class="cpm-lbl l">AVANT</span><span class="cpm-lbl r">APRÈS</span>
      <div class="cpm-empty">Lance le workflow une fois<br>pour activer l'aperçu en direct</div>
      <div class="cpm-spin"></div>
    </div>
    <div class="cpm-hint">Glisse pour comparer · double-clic pour zoomer à cet endroit</div>
    <div class="cpm-upd"><button class="cpm-upd-btn">⟳ Mettre à jour le node</button><span class="cpm-upd-msg"></span></div>
    <details class="cpm-new">
      <summary>＋ Nouveau profil</summary>
      <div class="cpm-newbody">
        <div class="cpm-drop">Dépose 1 à 5 vraies photos ici<br><small>ou clique pour choisir</small></div>
        <input type="file" multiple accept="image/*,.heic,.heif" hidden>
        <div class="cpm-thumbs"></div>
        <div class="cpm-row"><input class="cpm-name" placeholder="nom du profil (ex : nuit)"><button class="cpm-create" disabled>Créer</button></div>
        <div class="cpm-msg"></div>
      </div>
    </details>`;

  const $ = (q) => el.querySelector(q);
  const view = $(".cpm-view"), before = $(".before"), after = $(".after"), badge = $(".cpm-badge"), empty = $(".cpm-empty");
  const state = { zoom: false, cx: 0.5, cy: 0.35, seq: 0, timer: null, files: [] };

  // --- comparaison glissante
  // curseur natif invisible posé sur l'aperçu : le navigateur gère lui-même le glisser,
  // ce qui évite les conflits avec le canvas de ComfyUI et le glisser-déposer natif des images
  const range = $(".cpm-range");
  const setPos = () => view.style.setProperty("--pos", range.value + "%");
  range.addEventListener("input", setPos);
  for (const ev of ["pointerdown", "mousedown", "touchstart"])
    range.addEventListener(ev, (e) => e.stopPropagation()); // ne pas déplacer le node en glissant
  view.addEventListener("dragstart", (e) => e.preventDefault());

  // double-clic : zoom 100 % centré sur le point cliqué (coordonnées image, en tenant compte du letterbox)
  view.addEventListener("dblclick", (e) => {
    e.stopPropagation();
    if (state.zoom || !before.naturalWidth) return;
    const r = view.getBoundingClientRect();
    const s = Math.min(r.width / before.naturalWidth, r.height / before.naturalHeight);
    const w = before.naturalWidth * s, h = before.naturalHeight * s;
    const ox = (r.width - w) / 2, oy = (r.height - h) / 2;
    state.cx = Math.min(1, Math.max(0, (e.clientX - r.left - ox) / w));
    state.cy = Math.min(1, Math.max(0, (e.clientY - r.top - oy) / h));
    setZoom(true);
  });

  // --- bascule Image / Zoom
  const segBtns = el.querySelectorAll(".cpm-seg button");
  const setZoom = (z) => {
    state.zoom = z;
    segBtns.forEach((b) => b.classList.toggle("on", (b.dataset.v === "zoom") === z));
    refresh(0);
  };
  segBtns.forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); setZoom(b.dataset.v === "zoom"); }));

  // --- aperçu en direct
  const params = () => {
    const o = {};
    for (const w of node.widgets || []) if (PARAMS.includes(w.name)) o[w.name] = w.value;
    return o;
  };
  async function doRefresh() {
    const seq = ++state.seq;
    el.classList.add("loading");
    try {
      const res = await api.fetchApi("/color_profile/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ node_id: String(node.id), zoom: state.zoom, cx: state.cx, cy: state.cy, ...params() }),
      });
      const d = await res.json();
      if (seq !== state.seq) return; // une requête plus récente est partie
      if (!d.ok) {
        empty.style.display = "grid";
        empty.innerHTML = d.error === "no_profile" ? "Aucun profil : crée-en un ci-dessous"
          : d.error === "no_image" ? "Lance le workflow une fois<br>pour activer l'aperçu en direct" : "Erreur : " + d.error;
        return;
      }
      empty.style.display = "none";
      before.src = d.before;
      after.src = d.after;
      badge.textContent = (params().profile === "auto" ? "auto → " : "") + d.used;
      badge.classList.add("on");
    } catch (err) {
      console.error("[Color Profile Match]", err);
    } finally {
      if (seq === state.seq) el.classList.remove("loading");
    }
  }
  function refresh(delay = 180) {
    clearTimeout(state.timer);
    state.timer = setTimeout(doRefresh, delay);
  }

  // --- création de profil
  const drop = $(".cpm-drop"), input = $("input[type=file]"), thumbs = $(".cpm-thumbs");
  const nameIn = $(".cpm-name"), createBtn = $(".cpm-create"), msg = $(".cpm-msg");
  const canCreate = () => (createBtn.disabled = !(state.files.length && nameIn.value.trim()));
  const MAX_FILES = 8;
  const renderFiles = () => {
    thumbs.innerHTML = "";
    state.files.forEach((f, idx) => {
      const th = document.createElement("div");
      th.className = "th";
      th.title = "Retirer " + f.name;
      const i = document.createElement("img");
      i.src = URL.createObjectURL(f);
      th.appendChild(i);
      th.addEventListener("click", (e) => { e.stopPropagation(); state.files.splice(idx, 1); renderFiles(); });
      thumbs.appendChild(th);
    });
    msg.textContent = state.files.length ? `${state.files.length} photo(s) prête(s) · clique sur une vignette pour la retirer` : "";
    msg.className = "cpm-msg";
    canCreate();
  };
  // les nouvelles photos s'ajoutent à la sélection (doublons ignorés)
  const addFiles = (list) => {
    const key = (f) => `${f.name}|${f.size}|${f.lastModified}`;
    const seen = new Set(state.files.map(key));
    for (const f of list) {
      // HEIC : le type MIME est souvent vide (Windows, Chrome), on se fie aussi à l'extension
      const isImg = f.type.startsWith("image/") || /\.(heic|heif)$/i.test(f.name);
      if (!isImg || seen.has(key(f))) continue;
      if (state.files.length >= MAX_FILES) break;
      state.files.push(f);
      seen.add(key(f));
    }
    renderFiles();
  };
  const setFiles = (list) => { state.files = []; addFiles(list); };
  drop.addEventListener("click", (e) => { e.stopPropagation(); input.click(); });
  input.addEventListener("change", () => { addFiles(input.files); input.value = ""; });
  for (const ev of ["dragenter", "dragover"]) drop.addEventListener(ev, (e) => { e.preventDefault(); e.stopPropagation(); drop.classList.add("hov"); });
  for (const ev of ["dragleave", "drop"]) drop.addEventListener(ev, (e) => { e.preventDefault(); e.stopPropagation(); drop.classList.remove("hov"); });
  drop.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));
  nameIn.addEventListener("input", canCreate);
  nameIn.addEventListener("keydown", (e) => e.stopPropagation()); // ne pas déclencher les raccourcis ComfyUI
  createBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    createBtn.disabled = true;
    msg.className = "cpm-msg";
    msg.textContent = "Création…";
    const fd = new FormData();
    fd.append("name", nameIn.value.trim());
    // photos réduites à 1600 px avant l'envoi : upload rapide, pas de limite de taille côté serveur
    for (const f of state.files) fd.append("files", await shrink(f), f.name.replace(/\.\w+$/, "") + ".jpg");
    try {
      const d = await (await api.fetchApi("/color_profile/create", { method: "POST", body: fd })).json();
      if (!d.ok) throw new Error(d.error);
      updateProfileLists(d.profiles);
      const pw = node.widgets.find((w) => w.name === "profile");
      if (pw) { pw.value = d.name; pw.callback?.(d.name); }
      nameIn.value = ""; setFiles([]); // (réinitialise aussi le message)
      msg.className = "cpm-msg ok";
      msg.textContent = `Profil « ${d.name} » créé (${d.n} photo${d.n > 1 ? "s" : ""}) et sélectionné`;
      refresh(0);
    } catch (err) {
      msg.className = "cpm-msg err";
      msg.textContent = "Erreur : " + err.message;
    } finally {
      canCreate();
    }
  });

  // --- mise à jour du node (git pull + rechargement / redémarrage automatique si nécessaire)
  const updBtn = $(".cpm-upd-btn"), updMsg = $(".cpm-upd-msg");
  const say = (t, cls = "") => { updMsg.textContent = t; updMsg.className = cls; };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  updBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    updBtn.disabled = true;
    say("Recherche de mise à jour…");
    try {
      const d = await (await api.fetchApi("/color_profile/update", { method: "POST" })).json();
      if (!d.ok) throw new Error(d.error);
      if (!d.updated) { say(`Déjà à jour (${d.version})`, "ok"); return; }
      if (d.restart) {
        say("Mise à jour installée, redémarrage de ComfyUI…");
        await api.fetchApi("/color_profile/restart", { method: "POST" }).catch(() => {});
        await sleep(3000);
        for (let i = 0; i < 120; i++) { // attend que le serveur revienne, puis recharge la page
          try { if ((await fetch(api.apiURL ? api.apiURL("/color_profile/list") : "/color_profile/list")).ok) break; } catch {}
          await sleep(1000);
        }
        location.reload();
      } else if (d.reload_page) {
        say("Mise à jour installée, rechargement de la page…");
        await sleep(800);
        location.reload();
      } else {
        say(`Mise à jour installée et active (${d.version})`, "ok");
        refresh(0);
      }
    } catch (err) {
      say("Erreur : " + err.message, "err");
    } finally {
      updBtn.disabled = false;
    }
  });

  return { el, refresh, badge };
}

async function shrink(file, max = 1600) {
  try {
    const bmp = await createImageBitmap(file);
    const s = Math.min(1, max / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * s);
    c.height = Math.round(bmp.height * s);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    return await new Promise((r) => c.toBlob((b) => r(b || file), "image/jpeg", 0.95));
  } catch {
    return file; // format non lisible par le navigateur : envoi tel quel
  }
}

function updateProfileLists(profiles) {
  const values = ["auto", ...profiles];
  for (const n of app.graph?._nodes || []) {
    if (n.comfyClass !== NODE && n.type !== NODE) continue;
    const pw = n.widgets?.find((w) => w.name === "profile");
    if (pw) pw.options.values = values;
  }
}

app.registerExtension({
  name: "colorprofile.match.ui",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE) return;
    injectCSS();

    const onCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = onCreated?.apply(this, arguments);
      const panel = buildPanel(this);
      this.cpm = panel;

      const widget = this.addDOMWidget("cpm_panel", "cpm", panel.el, {
        serialize: false,
        hideOnZoom: false,
        getMinHeight: () => panelHeight(),
        getHeight: () => panelHeight(),
      });
      const details = panel.el.querySelector(".cpm-new");
      const panelHeight = () => PANEL_H + (details.open ? NEW_PROFILE_H : 0);
      widget.computeSize = (w) => [w, panelHeight()];
      details.addEventListener("toggle", () => {
        this.setSize([this.size[0], this.computeSize()[1]]);
        app.graph?.setDirtyCanvas?.(true, true);
        app.canvas?.setDirty?.(true, true);
      });

      // chaque réglage relance l'aperçu
      for (const w of this.widgets) {
        if (!PARAMS.includes(w.name)) continue;
        const cb = w.callback;
        w.callback = function () {
          const out = cb?.apply(this, arguments);
          panel.refresh();
          return out;
        };
      }
      this.setSize([Math.max(this.size[0], 400), this.computeSize()[1]]);
      return r;
    };

    const onExecuted = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
      onExecuted?.apply(this, arguments);
      this.cpm?.refresh(0);
    };
  },
});
