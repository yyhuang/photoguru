/**
 * PhotoGuru — Focus Mode JS
 *
 * All keyboard bindings are loaded dynamically from /api/config so the user
 * can remap by editing ~/.photoguru/config.json.
 */

"use strict";

// ── State ────────────────────────────────────────────────────────────────────
let photos = [];          // [{id, path, verdict, …}]
let cursor = 0;           // index into photos[]
let keymap = {};          // action → [key, …]
let preloaded = {};       // photo_id → HTMLImageElement (preload cache)
let stats = { keep: 0, delete: 0, undecided: 0, total: 0 };
const skipped = new Set();  // photo ids explicitly skipped THIS session only (never persisted)

// Two image elements for seamless cross-fade
let activeImg = 0;        // 0 or 1
const imgEls = [null, null];

// ── DOM refs ─────────────────────────────────────────────────────────────────
let $progress, $position, $tallyKeep, $tallyDel, $tallyUndec;
let $flash, $photoFrame, $verdictBadge, $filename;
let $progressBarFill;

// ── Boot ─────────────────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", async () => {
  $progress       = document.getElementById("progress");
  $position       = document.getElementById("position");
  $tallyKeep      = document.getElementById("tally-keep");
  $tallyDel       = document.getElementById("tally-del");
  $tallyUndec     = document.getElementById("tally-undec");
  $flash          = document.getElementById("flash");
  $photoFrame     = document.getElementById("photo-frame");
  $verdictBadge   = document.getElementById("verdict-badge");
  $filename       = document.getElementById("filename");
  $progressBarFill = document.getElementById("progress-bar-fill");

  // Create the two image layers
  for (let i = 0; i < 2; i++) {
    const img = document.createElement("img");
    img.className = "photo-img";
    img.style.opacity = i === 0 ? "1" : "0";
    $photoFrame.appendChild(img);
    imgEls[i] = img;
  }

  await loadConfig();
  await loadPhotos();
  await refreshStats();

  document.addEventListener("keydown", onKey);
});

// ── Data loading ──────────────────────────────────────────────────────────────
async function loadConfig() {
  const resp = await fetch("/api/config");
  const data = await resp.json();
  keymap = data.keymap;  // {keep:[…], delete:[…], skip:[…], prev:[…], undo:[…]}
  renderHints();
}

async function loadPhotos() {
  const resp = await fetch("/api/photos");
  photos = await resp.json();
  if (photos.length === 0) {
    document.getElementById("empty-state").classList.add("visible");
    return;
  }
  // If we arrived from the grid via double-click (/focus.html?photo=<id>),
  // open on that exact photo. Otherwise resume where you left off: jump to the
  // first still-undecided photo (keep/delete are persisted; skips are not, so
  // they count as undecided).
  const requested = requestedPhotoIndex();
  if (requested >= 0) {
    cursor = requested;
  } else {
    const firstUndecided = photos.findIndex(p => p.verdict === "undecided");
    cursor = firstUndecided >= 0 ? firstUndecided : 0;
  }
  showPhoto(cursor);
  preloadAhead(cursor);
}

/**
 * If the URL carries `?photo=<id>` (set when the grid double-click opens focus),
 * return the index of that photo in photos[]. Returns -1 when absent/unknown.
 */
function requestedPhotoIndex() {
  const param = new URLSearchParams(window.location.search).get("photo");
  if (param === null) return -1;
  const id = Number(param);
  if (!Number.isFinite(id)) return -1;
  return photos.findIndex(p => p.id === id);
}

async function refreshStats() {
  const resp = await fetch("/api/stats");
  stats = await resp.json();
  renderTally();
}

// ── Rendering ─────────────────────────────────────────────────────────────────
function renderTally() {
  $tallyKeep.textContent = `Keep ${stats.keep}`;
  $tallyDel.textContent  = `Delete ${stats.delete}`;
  $tallyUndec.textContent = `Undecided ${stats.undecided}`;

  const reviewed = stats.keep + stats.delete;
  $progress.textContent = `${reviewed} / ${stats.total} reviewed`;
  // NOTE: the progress bar reflects POSITION in the stream (set in showPhoto),
  // not reviewed count — so the bar and the "X / N" counter always agree.
}

function showPhoto(idx) {
  if (idx < 0 || idx >= photos.length) return;
  cursor = idx;
  const photo = photos[idx];

  // Pick the inactive image element and load into it
  const next = 1 - activeImg;
  const el = imgEls[next];

  const url = `/api/photos/${photo.id}/full`;

  // If preloaded, use the cached src — otherwise set directly
  el.src = url;

  // Cross-fade: show next, hide current
  el.onload = () => {
    imgEls[next].style.opacity = "1";
    imgEls[activeImg].style.opacity = "0";
    activeImg = next;
  };

  // Position counter + progress bar both track stream position, so they agree.
  $position.textContent = `${idx + 1} / ${photos.length}`;
  const pct = photos.length > 0 ? ((idx + 1) / photos.length) * 100 : 0;
  $progressBarFill.style.width = pct + "%";

  // Show verdict badge — persisted keep/delete take priority over the
  // session-only "skip" marker, which is purely visual and never saved.
  $verdictBadge.className = "";
  if (photo.verdict === "keep") {
    $verdictBadge.textContent = "Keep";
    $verdictBadge.classList.add("keep");
  } else if (photo.verdict === "delete") {
    $verdictBadge.textContent = "Delete";
    $verdictBadge.classList.add("delete");
  } else if (skipped.has(photo.id)) {
    $verdictBadge.textContent = "Skip";
    $verdictBadge.classList.add("skip");
  } else {
    $verdictBadge.textContent = "";
  }

  // Filename
  const parts = photo.path.split(/[/\\]/);
  $filename.textContent = parts[parts.length - 1];
}

function renderHints() {
  // Render bottom hints from keymap
  const bottom = document.getElementById("bottombar");
  bottom.innerHTML = "";

  const hints = [
    { action: "delete", label: "Delete", cls: "hint-delete" },
    { action: "skip",   label: "Skip",   cls: "hint-skip"   },
    { action: "prev",   label: "Prev",   cls: "hint-prev"   },
    { action: "keep",   label: "Keep",   cls: "hint-keep"   },
    { action: "undo",   label: "Undo",   cls: "hint-undo"   },
  ];

  for (const h of hints) {
    const keys = keymap[h.action] || [];
    const div = document.createElement("div");
    div.className = `hint ${h.cls}`;
    const keySpans = keys.map(k => `<span class="key">${escHtml(displayKey(k))}</span>`).join(" ");
    div.innerHTML = `${keySpans} <span>${h.label}</span>`;
    bottom.appendChild(div);
  }
}

function displayKey(k) {
  const map = {
    "ArrowRight": "→", "ArrowLeft": "←", "ArrowDown": "↓", "ArrowUp": "↑",
    " ": "Space",
  };
  return map[k] || k;
}

function escHtml(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// ── Flash animation ───────────────────────────────────────────────────────────
let flashTimer = null;
function flash(type) {
  if (flashTimer) clearTimeout(flashTimer);
  $flash.className = type + " show";
  flashTimer = setTimeout(() => {
    $flash.className = type;
    flashTimer = setTimeout(() => { $flash.className = ""; }, 100);
  }, 140);
}

// ── Keyboard handler ──────────────────────────────────────────────────────────
async function onKey(e) {
  if (photos.length === 0) return;

  // Don't intercept if focus is in an input
  if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;

  const key = e.key;

  // Esc returns to the grid home (mirrors the `‹ Grid` back-arrow). Pure
  // navigation — not a verdict key, so it never touches the shared keymap.
  if (key === "Escape") {
    e.preventDefault();
    window.location.href = "/";
    return;
  }

  // Determine action from keymap
  let action = null;
  for (const [act, keys] of Object.entries(keymap)) {
    if (keys.includes(key)) { action = act; break; }
  }

  // Also handle Cmd+Z / Ctrl+Z as undo
  if ((e.metaKey || e.ctrlKey) && key === "z") {
    action = "undo";
  }

  if (!action) return;
  e.preventDefault();

  switch (action) {
    case "keep":
      await setVerdict("keep");
      flash("keep");
      advance(1);
      break;
    case "delete":
      await setVerdict("delete");
      flash("delete");
      advance(1);
      break;
    case "skip":
      skipped.add(photos[cursor].id);
      advance(1);
      break;
    case "prev":
      advance(-1);
      break;
    case "undo":
      await doUndo();
      break;
  }
}

async function setVerdict(verdict) {
  const photo = photos[cursor];
  if (!photo) return;
  const resp = await fetch(`/api/photos/${photo.id}/verdict`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ verdict }),
  });
  if (resp.ok) {
    photo.verdict = verdict;
    skipped.delete(photo.id);  // a real decision clears the session skip marker
    await refreshStats();
  }
}

async function doUndo() {
  const resp = await fetch("/api/undo", { method: "POST" });
  if (!resp.ok) return;  // stack empty
  const result = await resp.json();
  // result.changes is [{photo_id, verdict}, ...] — update each local record
  let lastIdx = -1;
  for (const change of result.changes) {
    const p = photos.find(x => x.id === change.photo_id);
    if (p) {
      p.verdict = change.verdict;
      const idx = photos.indexOf(p);
      if (idx !== -1) lastIdx = idx;
    }
  }
  // For focus-mode: navigate to the last changed photo (single-photo undo = same as before)
  if (lastIdx !== -1) showPhoto(lastIdx);
  await refreshStats();
}

function advance(delta) {
  const next = cursor + delta;
  if (next < 0 || next >= photos.length) return;
  showPhoto(next);
  preloadAhead(next);
}

// ── Preloading ────────────────────────────────────────────────────────────────
function preloadAhead(idx) {
  // Preload next 3 images
  for (let i = 1; i <= 3; i++) {
    const j = idx + i;
    if (j >= photos.length) break;
    const pid = photos[j].id;
    if (!preloaded[pid]) {
      const img = new Image();
      img.src = `/api/photos/${pid}/full`;
      preloaded[pid] = img;
    }
  }
}
