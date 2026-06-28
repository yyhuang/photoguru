/**
 * PhotoGuru landing screen — choose a culling project.
 *
 * The app always lands here first (no auto-resume). Lists past folders as
 * culling projects with progress, and opens a new/known folder as the active
 * library. Opening a folder POSTs to /api/libraries/open (which scans + makes
 * it the active store) and then navigates to the grid home (/grid.html).
 */

const $recentsList = document.getElementById("recents-list");
const $recentsEmpty = document.getElementById("recents-empty");
const $folderPath = document.getElementById("folder-path");
const $openBtn = document.getElementById("open-folder-btn");
const $openError = document.getElementById("open-error");

/** Escape text for safe insertion into innerHTML. */
function esc(s) {
  const div = document.createElement("div");
  div.textContent = s == null ? "" : String(s);
  return div.innerHTML;
}

/** Human-readable cull progress for a recents row's stats, or a placeholder. */
function progressSummary(row) {
  if (row.missing) return "moved / missing";
  const s = row.stats;
  if (!s || !s.total) return "no photos yet";
  const reviewed = (s.keep || 0) + (s.delete || 0);
  const pct = Math.round((reviewed / s.total) * 100);
  return `${s.delete || 0} deleted · ${pct}% reviewed`;
}

/** Tidy an ISO-8601 last_opened string into "YYYY-MM-DD HH:MM". */
function fmtOpened(iso) {
  if (!iso) return "";
  return String(iso).replace("T", " ").slice(0, 16);
}

/** Render the recents list (most-recent first). */
function renderRecents(rows) {
  $recentsList.innerHTML = "";
  if (!rows.length) {
    $recentsEmpty.classList.remove("hidden");
    return;
  }
  $recentsEmpty.classList.add("hidden");

  for (const row of rows) {
    const li = document.createElement("li");
    li.className = "recent-row" + (row.missing ? " missing" : "");
    li.innerHTML =
      `<span class="recent-name">${esc(row.name)}</span>` +
      `<span class="recent-progress">${esc(progressSummary(row))}</span>` +
      `<span class="recent-opened">${esc(fmtOpened(row.last_opened))}</span>`;
    li.title = row.path;
    li.addEventListener("click", () => openLibrary(row.path));
    $recentsList.appendChild(li);
  }
}

/** Fetch and render the recents index. */
async function loadRecents() {
  try {
    const rows = await fetch("/api/recents").then((r) => r.json());
    renderRecents(rows);
  } catch (e) {
    showError("Could not load recent projects.");
  }
}

function showError(msg) {
  $openError.textContent = msg;
  $openError.classList.remove("hidden");
}

function clearError() {
  $openError.textContent = "";
  $openError.classList.add("hidden");
}

/**
 * Open `path` as the active library, then go to the grid home.
 * On failure (e.g. folder missing) surface the server's message.
 */
async function openLibrary(path) {
  if (!path || !path.trim()) {
    showError("Enter a folder path to open.");
    return;
  }
  clearError();
  $openBtn.disabled = true;
  try {
    const res = await fetch("/api/libraries/open", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: path.trim() }),
    });
    if (!res.ok) {
      const detail = await res.json().catch(() => ({}));
      showError(detail.detail || `Could not open folder (HTTP ${res.status}).`);
      return;
    }
    // Active library is now set server-side — enter the grid.
    window.location.href = "/grid.html";
  } catch (e) {
    showError("Could not reach the server.");
  } finally {
    $openBtn.disabled = false;
  }
}

/**
 * Handle the "Open folder…" button.
 *
 * In the native pywebview window a Python bridge (window.pywebview.api) exposes
 * `pick_folder`, which opens the OS folder dialog and returns the chosen
 * absolute path. In a plain browser (`--web`) that bridge is absent, so we fall
 * back to whatever path the user typed into the text field.
 */
async function onOpenClick() {
  const api = window.pywebview && window.pywebview.api;
  if (api && api.pick_folder) {
    clearError();
    let picked = null;
    try {
      picked = await api.pick_folder();
    } catch (e) {
      showError("Folder picker unavailable.");
      return;
    }
    if (picked) {
      $folderPath.value = picked;
      openLibrary(picked);
    }
    return;
  }
  // Browser fallback: use the typed path.
  openLibrary($folderPath.value);
}

$openBtn.addEventListener("click", onOpenClick);
$folderPath.addEventListener("keydown", (e) => {
  if (e.key === "Enter") openLibrary($folderPath.value);
});

loadRecents();
