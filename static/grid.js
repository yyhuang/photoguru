/**
 * PhotoGuru — Grid Mode JS (Step 4: keyboard judging + undo)
 *
 * Renders the contact-sheet grid from /api/photos.
 * Applies verdict tints (keep/delete/undecided) via CSS classes.
 *
 * Selection (transient, never sent to server):
 *   click           → select only that tile; set anchor
 *   shift-click     → range from anchor to clicked tile; anchor stays
 *   ⌘/ctrl-click   → toggle tile in/out; set anchor to it
 *   mousedown on    → rubber-band drag box; intersecting tiles selected
 *     empty space      (additive if ⌘/ctrl held at drag start)
 *   click on empty  → clear selection (no drag / below threshold)
 *
 * Keyboard judging (step 4):
 *   keymap.keep keys  → POST verdict=keep for all selected ids
 *   keymap.delete keys → POST verdict=delete for all selected ids
 *   keymap.undo / ⌘Z/Ctrl-Z → POST /api/undo, restore verdicts
 *   Selection persists after judging (user sees tint + blue ring).
 */

"use strict";

// ── DOM refs ──────────────────────────────────────────────────────────────────
let $progress, $tallyKeep, $tallyDel, $tallyUndec, $grid, $gridWrap, $rubberBand;

// ── Keymap (loaded from /api/config on boot) ──────────────────────────────────
/**
 * @type {{ keep: string[], delete: string[], skip: string[], prev: string[], undo: string[] }}
 */
let keymap = { keep: [], delete: [], skip: [], prev: [], undo: [] };

// ── Photo data ────────────────────────────────────────────────────────────────
/** @type {Array<{id: number, filename: string, verdict: string}>} */
let photos = [];

// ── Filter state ──────────────────────────────────────────────────────────────
/** Currently active filter chip. One of: "all"|"keep"|"delete"|"undecided"|"skip" */
let activeFilter = "all";

/**
 * Session-only set of skipped photo ids.
 * Populated by step 6; empty here so the Skip chip correctly shows nothing.
 * @type {Set<number>}
 */
const skippedIds = new Set();

// ── Selection state ───────────────────────────────────────────────────────────
/** @type {Set<number>} photo ids currently selected */
const selectedIds = new Set();

/** Index (into photos[]) of the anchor tile, or -1 if none. */
let anchorIndex = -1;

// ── Pure helpers (no DOM — easy to reason about) ──────────────────────────────

/**
 * Compute the set of indices in the closed range [a, b] (order-independent).
 * @param {number} anchorIdx
 * @param {number} clickIdx
 * @returns {number[]}
 */
function computeRange(anchorIdx, clickIdx) {
  const lo = Math.min(anchorIdx, clickIdx);
  const hi = Math.max(anchorIdx, clickIdx);
  const result = [];
  for (let i = lo; i <= hi; i++) result.push(i);
  return result;
}

/**
 * Returns true if two axis-aligned rectangles intersect (touching counts).
 * Each rect: { left, top, right, bottom }
 * @param {{ left: number, top: number, right: number, bottom: number }} a
 * @param {{ left: number, top: number, right: number, bottom: number }} b
 * @returns {boolean}
 */
function rectsIntersect(a, b) {
  return a.left <= b.right &&
         a.right >= b.left &&
         a.top <= b.bottom &&
         a.bottom >= b.top;
}

// ── Selection helpers ─────────────────────────────────────────────────────────

/** Apply the selected class to tiles that match selectedIds; clear others. */
function syncSelectionDOM() {
  $grid.querySelectorAll(".grid-tile").forEach(tile => {
    const id = Number(tile.dataset.photoId);
    if (selectedIds.has(id)) {
      tile.classList.add("selected");
    } else {
      tile.classList.remove("selected");
    }
  });
}

/** Select exactly one photo by index. */
function selectOne(idx) {
  selectedIds.clear();
  selectedIds.add(photos[idx].id);
  anchorIndex = idx;
  syncSelectionDOM();
}

/** Select the range [anchor, idx]; anchor does not change. */
function selectRange(idx) {
  const effectiveAnchor = anchorIndex >= 0 ? anchorIndex : idx;
  const indices = computeRange(effectiveAnchor, idx);
  selectedIds.clear();
  for (const i of indices) selectedIds.add(photos[i].id);
  // anchorIndex stays
  syncSelectionDOM();
}

/** Toggle one photo (⌘/ctrl-click). */
function toggleOne(idx) {
  const id = photos[idx].id;
  if (selectedIds.has(id)) {
    selectedIds.delete(id);
  } else {
    selectedIds.add(id);
  }
  anchorIndex = idx;
  syncSelectionDOM();
}

/** Clear all selection. */
function clearSelection() {
  selectedIds.clear();
  anchorIndex = -1;
  syncSelectionDOM();
}

// ── Click handling ────────────────────────────────────────────────────────────

/**
 * Handle a click (after drag disambiguation) on the grid or a tile.
 * @param {MouseEvent} e
 * @param {boolean} wasDrag — true if the pointer moved beyond threshold (should not happen here, but guard)
 */
function handleGridClick(e) {
  const tile = /** @type {Element} */ (e.target).closest(".grid-tile");

  if (!tile) {
    // Clicked empty grid space — clear selection
    clearSelection();
    return;
  }

  const idx = Number(tile.dataset.index);
  const isMeta = e.metaKey || e.ctrlKey;
  const isShift = e.shiftKey;

  if (isMeta) {
    toggleOne(idx);
  } else if (isShift) {
    selectRange(idx);
  } else {
    selectOne(idx);
  }
}

// ── Rubber-band drag ──────────────────────────────────────────────────────────
const DRAG_THRESHOLD = 4; // pixels before we treat it as a drag

let dragState = null; // null when no drag in progress

/**
 * @typedef {{ startX: number, startY: number, additive: boolean, moved: boolean }} DragState
 */

function startDrag(e) {
  // Only start rubber-band on direct grid / grid-wrap hits (not on a tile)
  const tile = /** @type {Element} */ (e.target).closest(".grid-tile");
  if (tile) return; // tile clicks handled separately via click event

  // Prevent native text/image selection drag
  e.preventDefault();

  dragState = {
    startX: e.clientX,
    startY: e.clientY,
    additive: e.metaKey || e.ctrlKey,
    moved: false,
    /** @type {Set<number>} ids that were selected before this drag started */
    priorIds: new Set(selectedIds),
  };
}

function moveDrag(e) {
  if (!dragState) return;

  const dx = e.clientX - dragState.startX;
  const dy = e.clientY - dragState.startY;

  if (!dragState.moved && Math.sqrt(dx * dx + dy * dy) < DRAG_THRESHOLD) return;

  dragState.moved = true;

  // Show rubber-band box
  const x1 = Math.min(e.clientX, dragState.startX);
  const y1 = Math.min(e.clientY, dragState.startY);
  const x2 = Math.max(e.clientX, dragState.startX);
  const y2 = Math.max(e.clientY, dragState.startY);

  $rubberBand.style.display = "block";
  $rubberBand.style.left   = `${x1}px`;
  $rubberBand.style.top    = `${y1}px`;
  $rubberBand.style.width  = `${x2 - x1}px`;
  $rubberBand.style.height = `${y2 - y1}px`;

  // Compute which tiles intersect
  const box = { left: x1, top: y1, right: x2, bottom: y2 };

  const newIds = new Set(dragState.additive ? dragState.priorIds : []);
  $grid.querySelectorAll(".grid-tile").forEach(tile => {
    const r = tile.getBoundingClientRect();
    const tileRect = { left: r.left, top: r.top, right: r.right, bottom: r.bottom };
    if (rectsIntersect(box, tileRect)) {
      newIds.add(Number(tile.dataset.photoId));
    }
  });

  selectedIds.clear();
  for (const id of newIds) selectedIds.add(id);
  syncSelectionDOM();
}

function endDrag(e) {
  if (!dragState) return;

  $rubberBand.style.display = "none";

  if (!dragState.moved) {
    // Treat as a click-on-empty — clear selection (startDrag only fires on
    // non-tile targets, so this path = click on empty grid space)
    clearSelection();
  }

  dragState = null;
}

// ── Verdict helpers ───────────────────────────────────────────────────────────

/**
 * Apply the correct tint class to a single tile DOM element.
 * `undecided` (or any unrecognised verdict) → remove all tint classes.
 * @param {number} id - photo id
 * @param {string} verdict - "keep" | "delete" | "undecided"
 */
function applyVerdictToTile(id, verdict) {
  const tile = $grid.querySelector(`[data-photo-id="${id}"]`);
  if (!tile) return;
  tile.classList.remove("keep", "delete");
  if (verdict === "keep" || verdict === "delete") {
    tile.classList.add(verdict);
  }
}

/**
 * Add the skip badge (faint gray dot) to a tile by photo id.
 * Safe to call if already skipped (idempotent).
 * @param {number} id
 */
function applySkipBadge(id) {
  const tile = $grid.querySelector(`[data-photo-id="${id}"]`);
  if (!tile) return;
  tile.classList.add("skipped");
}

/**
 * Remove the skip badge from a tile by photo id.
 * Safe to call if not skipped (idempotent).
 * @param {number} id
 */
function removeSkipBadge(id) {
  const tile = $grid.querySelector(`[data-photo-id="${id}"]`);
  if (!tile) return;
  tile.classList.remove("skipped");
}

/**
 * Mark all selected ids as skipped (session-only; never persisted).
 * Set semantics — pressing skip again on already-skipped tiles is a no-op.
 * Does NOT clear selection (consistent with judging).
 * Does NOT send any server request.
 */
function skipSelection() {
  if (selectedIds.size === 0) return;

  for (const id of selectedIds) {
    skippedIds.add(id);
    applySkipBadge(id);
  }

  // Re-apply filter so the Skip chip shows newly-skipped tiles,
  // and other filters remain consistent.
  applyFilter();
}

// ── Filter ────────────────────────────────────────────────────────────────────

/**
 * Show tiles that match `activeFilter`; hide the rest with `.hidden`.
 * Purely visual — does not touch selectedIds, verdicts, or persistence.
 *
 * Tile verdict is read from its classList (kept in sync by applyVerdictToTile
 * and renderGrid), so we don't need to re-fetch photos[].
 */
function applyFilter() {
  $grid.querySelectorAll(".grid-tile").forEach(tile => {
    const id = Number(tile.dataset.photoId);
    let matches;
    if (activeFilter === "all") {
      matches = true;
    } else if (activeFilter === "skip") {
      matches = skippedIds.has(id);
    } else if (activeFilter === "undecided") {
      // undecided = neither keep nor delete class
      matches = !tile.classList.contains("keep") && !tile.classList.contains("delete");
    } else {
      // "keep" or "delete"
      matches = tile.classList.contains(activeFilter);
    }
    tile.classList.toggle("hidden", !matches);
  });
}

/**
 * POST verdict for selected ids, then update local state + DOM.
 * Selection is intentionally preserved so the user can see what they judged.
 * @param {"keep"|"delete"} verdict
 */
async function judgeSelection(verdict) {
  if (selectedIds.size === 0) return;

  const ids = [...selectedIds];
  const res = await fetch("/api/photos/verdict", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids, verdict }),
  });
  if (!res.ok) return;

  // Update local photos[] and tile tints
  for (const id of ids) {
    const photo = photos.find(p => p.id === id);
    if (photo) photo.verdict = verdict;
    applyVerdictToTile(id, verdict);
    // A real verdict resolves the deferral — clear any session skip badge.
    if (skippedIds.has(id)) {
      skippedIds.delete(id);
      removeSkipBadge(id);
    }
  }

  // Refresh tally
  const stats = await fetch("/api/stats").then(r => r.json());
  renderTally(stats);

  // Re-apply filter so tiles that no longer match the active chip disappear
  applyFilter();
}

/**
 * POST /api/undo, then restore verdicts in local state + DOM.
 * Selection is left unchanged.
 */
async function undoLast() {
  const res = await fetch("/api/undo", { method: "POST" });
  if (res.status === 404) return; // empty stack — silent no-op
  if (!res.ok) return;

  const data = await res.json(); // { changes: [{photo_id, verdict}] }
  for (const { photo_id, verdict } of data.changes) {
    const photo = photos.find(p => p.id === photo_id);
    if (photo) photo.verdict = verdict;
    applyVerdictToTile(photo_id, verdict);
  }

  // Refresh tally
  const stats = await fetch("/api/stats").then(r => r.json());
  renderTally(stats);

  // Re-apply filter so tiles that returned to undecided re-appear if needed
  applyFilter();
}

/**
 * Keyboard handler for judging and undo.
 * Skip, prev, and arrow-navigation are out of scope for this step.
 * @param {KeyboardEvent} e
 */
function handleKeydown(e) {
  // Defensive: ignore if focus is in an input / textarea
  if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;

  // ⌘Z / Ctrl-Z (platform undo shortcut) always triggers undo
  const isUndoShortcut = (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z";

  if (keymap.keep.includes(e.key)) {
    e.preventDefault();
    judgeSelection("keep");
  } else if (keymap.delete.includes(e.key)) {
    e.preventDefault();
    judgeSelection("delete");
  } else if (keymap.skip.includes(e.key)) {
    e.preventDefault();
    skipSelection();
  } else if (isUndoShortcut || keymap.undo.includes(e.key)) {
    e.preventDefault();
    undoLast();
  }
  // All other keys (including prev) are ignored here.
}

// ── Boot ──────────────────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", async () => {
  $progress   = document.getElementById("progress");
  $tallyKeep  = document.getElementById("tally-keep");
  $tallyDel   = document.getElementById("tally-del");
  $tallyUndec = document.getElementById("tally-undec");
  $grid       = document.getElementById("grid");
  $gridWrap   = document.getElementById("grid-wrap");

  // Create rubber-band element (appended to body so position: fixed works)
  $rubberBand = document.createElement("div");
  $rubberBand.id = "rubber-band";
  document.body.appendChild($rubberBand);

  const [photosData, stats, config] = await Promise.all([
    fetch("/api/photos").then(r => r.json()),
    fetch("/api/stats").then(r => r.json()),
    fetch("/api/config").then(r => r.json()),
  ]);

  // Store keymap for keyboard judging
  keymap = config.keymap;

  photos = photosData;
  renderTally(stats);
  renderGrid(photos);
  wireInteraction();
  wireFilterChips();
  wireSizeSlider();

  // Apply initial filter (default "all" — effectively a no-op, but ensures
  // .hidden is consistent from the start if the default ever changes)
  applyFilter();

  // Resume invariant: on launch, scroll the first still-undecided photo into
  // view (keep/delete are persisted; the grid opens at the top otherwise).
  scrollToFirstUndecided();

  // Keyboard judging + undo (step 4)
  document.addEventListener("keydown", handleKeydown);
});

/**
 * Scroll the first photo whose verdict is still "undecided" into view, so the
 * grid resumes where culling left off. No-op when everything is decided or the
 * tile isn't found. Skips are session-only (empty at launch), so a freshly
 * loaded undecided photo is simply the first one without a keep/delete verdict.
 */
function scrollToFirstUndecided() {
  const first = photos.find(p => p.verdict === "undecided");
  if (!first) return;
  const tile = $grid.querySelector(`[data-photo-id="${first.id}"]`);
  if (tile) tile.scrollIntoView({ block: "center" });
}

// ── Tally / progress bar ──────────────────────────────────────────────────────
function renderTally(stats) {
  $tallyKeep.textContent  = `Keep ${stats.keep}`;
  $tallyDel.textContent   = `Delete ${stats.delete}`;
  $tallyUndec.textContent = `Undecided ${stats.undecided}`;

  const reviewed = stats.keep + stats.delete;
  $progress.textContent = `${reviewed} / ${stats.total} reviewed`;
}

// ── Grid rendering ────────────────────────────────────────────────────────────
function renderGrid(photosArr) {
  $grid.innerHTML = "";

  photosArr.forEach((photo, idx) => {
    const tile = document.createElement("div");
    tile.className = "grid-tile";
    if (photo.verdict === "keep" || photo.verdict === "delete") {
      tile.classList.add(photo.verdict);
    }
    tile.dataset.photoId = String(photo.id);
    tile.dataset.index   = String(idx);

    const img = document.createElement("img");
    img.src     = `/api/photos/${photo.id}/thumb`;
    img.alt     = "";
    img.loading = "lazy";
    img.className = "grid-thumb";
    tile.appendChild(img);

    $grid.appendChild(tile);
  });
}

// ── Wire interaction ──────────────────────────────────────────────────────────
function wireInteraction() {
  // Click — tile or empty grid space.
  // Listen on $gridWrap so clicks on the padding below the grid are caught too.
  // handleGridClick uses e.target.closest(".grid-tile") to distinguish tile vs empty.
  $gridWrap.addEventListener("click", e => {
    // If a rubber-band drag just ended (moved), suppress the spurious click.
    if (_suppressNextClick) {
      _suppressNextClick = false;
      return;
    }
    handleGridClick(e);
  });

  // Double-click a tile → open it in focus mode. Focus reads ?photo=<id>
  // and starts on that exact photo; `‹ Grid` / Esc bring you back here.
  $gridWrap.addEventListener("dblclick", e => {
    const tile = /** @type {Element} */ (e.target).closest(".grid-tile");
    if (!tile) return;
    window.location.href = `/focus.html?photo=${tile.dataset.photoId}`;
  });

  // Mousedown on grid-wrap (not on a tile) → rubber-band start
  $gridWrap.addEventListener("mousedown", e => {
    if (e.button !== 0) return;
    startDrag(e);
  });

  // Mousemove and mouseup on document so drag works even if pointer leaves grid
  document.addEventListener("mousemove", moveDrag);
  document.addEventListener("mouseup", e => {
    if (!dragState) return;
    const wasMoved = dragState.moved;
    endDrag(e);
    if (wasMoved) {
      // A rubber-band drag just completed; suppress the click event that
      // the browser will fire next on the mouseup target
      _suppressNextClick = true;
    }
  });
}

/** True for one event cycle after a rubber-band drag ends, to eat the spurious click. */
let _suppressNextClick = false;

// ── Filter chip wiring ────────────────────────────────────────────────────────

/**
 * Wire click handlers on the #filter-chips buttons.
 * Clicking a chip sets activeFilter, moves the .active class, and calls applyFilter().
 */
function wireFilterChips() {
  const container = document.getElementById("filter-chips");
  if (!container) return;

  container.addEventListener("click", e => {
    const chip = /** @type {Element} */ (e.target).closest(".chip");
    if (!chip) return;

    const filter = chip.dataset.filter;
    if (!filter || filter === activeFilter) return;

    activeFilter = filter;

    // Move .active to the clicked chip only
    container.querySelectorAll(".chip").forEach(c => c.classList.remove("active"));
    chip.classList.add("active");

    applyFilter();
  });
}

// ── Size slider wiring ────────────────────────────────────────────────────────

/** localStorage key for the persisted tile size. */
const TILE_SIZE_KEY = "photoguru.tileSize";

/** Default tile minimum width in pixels (matches CSS fallback). */
const TILE_SIZE_DEFAULT = 140;

/**
 * Apply a tile size (px) to the grid via the --tile-min CSS custom property.
 * @param {number} px
 */
function applyTileSize(px) {
  if ($grid) {
    $grid.style.setProperty("--tile-min", `${px}px`);
  }
}

/**
 * Wire the #size-slider range input.
 * - Reads any previously saved value from localStorage and applies it on boot.
 * - On user input, updates --tile-min on #grid and saves the new value.
 * Guards for localStorage being unavailable (e.g. private browsing).
 */
function wireSizeSlider() {
  const slider = /** @type {HTMLInputElement|null} */ (document.getElementById("size-slider"));
  if (!slider) return;

  // Restore persisted size (or use the default).
  let saved = TILE_SIZE_DEFAULT;
  try {
    const raw = localStorage.getItem(TILE_SIZE_KEY);
    if (raw !== null) {
      const parsed = parseInt(raw, 10);
      if (!isNaN(parsed)) saved = parsed;
    }
  } catch (_) {
    // localStorage unavailable — silently use the default.
  }
  slider.value = String(saved);
  applyTileSize(saved);

  // Update CSS var and persist on every slider movement.
  slider.addEventListener("input", () => {
    const px = parseInt(slider.value, 10);
    applyTileSize(px);
    try {
      localStorage.setItem(TILE_SIZE_KEY, String(px));
    } catch (_) {
      // localStorage unavailable — just update the CSS, no persistence.
    }
  });
}
