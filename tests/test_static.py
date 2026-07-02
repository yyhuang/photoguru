"""Tests for static file serving — grid home + focus.html.

Written BEFORE implementation (Red phase, TDD step 2).
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.store import PhotoStore
from src.source import LocalFolderSource


@pytest.fixture
def app_client(photo_dir: Path, tmp_path: Path) -> TestClient:
    """Reuse the same fixture pattern as test_api.py."""
    db_path = tmp_path / "test.db"
    thumb_dir = tmp_path / "thumbs"
    config_path = tmp_path / "config.json"
    store = PhotoStore(str(db_path))
    source = LocalFolderSource(str(photo_dir))
    for r in source.scan():
        store.upsert_photo(r)
    app = create_app(store=store, thumb_dir=str(thumb_dir), config_path=str(config_path))
    return TestClient(app)


class TestGridHomePage:
    def test_root_returns_200(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert resp.status_code == 200

    def test_root_is_html(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert "text/html" in resp.headers["content-type"]

    def test_root_contains_grid_container(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'id="grid"' in resp.text

    def test_root_contains_topbar(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'id="topbar"' in resp.text


class TestFocusPage:
    def test_focus_returns_200(self, app_client: TestClient) -> None:
        resp = app_client.get("/focus.html")
        assert resp.status_code == 200

    def test_focus_is_html(self, app_client: TestClient) -> None:
        resp = app_client.get("/focus.html")
        assert "text/html" in resp.headers["content-type"]

    def test_focus_contains_photo_frame(self, app_client: TestClient) -> None:
        resp = app_client.get("/focus.html")
        assert 'id="photo-frame"' in resp.text

    def test_focus_contains_topbar(self, app_client: TestClient) -> None:
        resp = app_client.get("/focus.html")
        assert 'id="topbar"' in resp.text


class TestFilterChips:
    """Assert the five filter chips are present in the grid home page markup."""

    def test_chip_all(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'data-filter="all"' in resp.text

    def test_chip_keep(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'data-filter="keep"' in resp.text

    def test_chip_delete(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'data-filter="delete"' in resp.text

    def test_chip_undecided(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'data-filter="undecided"' in resp.text

    def test_chip_skip(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'data-filter="skip"' in resp.text

    def test_all_chip_active_by_default(self, app_client: TestClient) -> None:
        """The All chip must carry the 'active' class on initial load."""
        resp = app_client.get("/grid.html")
        # Quick check: the active chip appears before other chips
        assert 'class="chip active" data-filter="all"' in resp.text


class TestStaticAssets:
    def test_grid_js_served(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert resp.status_code == 200

    def test_app_js_served(self, app_client: TestClient) -> None:
        resp = app_client.get("/app.js")
        assert resp.status_code == 200


class TestGridFocusNavigation:
    """Step 7: grid <-> focus navigation + resume-at-undecided on launch.

    No JS runner in the prototype, so behaviour is asserted via served HTML/JS
    source anchors (matching the convention used for grid steps 2/5) and then
    verified manually with `uv run python main.py --web`.
    """

    # --- Focus mode gains a `‹ Grid` back-arrow (returns to grid home) ---
    def test_focus_has_back_to_grid_element(self, app_client: TestClient) -> None:
        resp = app_client.get("/focus.html")
        assert 'id="back-to-grid"' in resp.text

    def test_focus_back_arrow_has_label(self, app_client: TestClient) -> None:
        resp = app_client.get("/focus.html")
        assert "‹ Grid" in resp.text  # ‹ Grid

    def test_focus_back_arrow_points_to_grid_home(self, app_client: TestClient) -> None:
        resp = app_client.get("/focus.html")
        assert 'href="/"' in resp.text

    # --- grid.js: double-click a tile opens focus on that photo ---
    def test_grid_js_has_dblclick_handler(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "dblclick" in resp.text

    def test_grid_js_navigates_to_focus_with_photo_param(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "focus.html?photo=" in resp.text

    # --- grid.js: resume-at-undecided scrolls the first undecided tile in view ---
    def test_grid_js_scrolls_to_first_undecided(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "scrollIntoView" in resp.text

    # --- app.js (focus): reads ?photo= to open on the requested tile ---
    def test_focus_js_reads_photo_url_param(self, app_client: TestClient) -> None:
        resp = app_client.get("/app.js")
        assert "URLSearchParams" in resp.text

    # --- app.js (focus): Esc returns to the grid home ---
    def test_focus_js_esc_returns_to_grid(self, app_client: TestClient) -> None:
        resp = app_client.get("/app.js")
        assert "Escape" in resp.text


class TestSizeSlider:
    """Step 8: tile-size / density slider in the grid toolbar.

    No JS runner in the prototype — behaviour is asserted via served HTML/JS
    source anchors, then verified manually with `uv run python main.py --web`.
    """

    # --- grid.html: slider element present in toolbar ---
    def test_grid_home_has_size_slider(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'id="size-slider"' in resp.text

    def test_grid_home_slider_is_range_input(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'type="range"' in resp.text

    # --- grid.js: slider wiring and CSS custom property ---
    def test_grid_js_references_size_slider(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "size-slider" in resp.text

    def test_grid_js_uses_tile_min_css_var(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "--tile-min" in resp.text

    def test_grid_js_persists_to_localstorage(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "localStorage" in resp.text

    def test_grid_js_has_wire_size_slider_fn(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "wireSizeSlider" in resp.text

    # --- style.css: grid uses the CSS custom property seam ---
    def test_css_grid_uses_tile_min_var(self, app_client: TestClient) -> None:
        resp = app_client.get("/style.css")
        assert "--tile-min" in resp.text


class TestViewActions:
    """Export flow step 5 — per-verdict action buttons next to the filter chips.

    Spec: plan/PLAN-export-flow.md. Buttons act on the current filter view;
    only keep (Copy to…) and delete (Move to Folder… / Move to Trash) views
    have buttons. Source anchors, Red phase first; feel verified manually.
    """

    # --- grid.html: actions container + divider, between chips and slider ---
    def test_grid_home_has_view_actions_container(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'id="view-actions"' in resp.text

    def test_grid_home_has_toolbar_divider(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'id="view-actions-divider"' in resp.text

    def test_divider_sits_between_chips_and_actions(self, app_client: TestClient) -> None:
        """Chips, then divider, then actions — placement decision #6."""
        html = app_client.get("/grid.html").text
        chips = html.index('id="filter-chips"')
        divider = html.index('id="view-actions-divider"')
        actions = html.index('id="view-actions"')
        slider = html.index('id="size-slider-wrap"')
        assert chips < divider < actions < slider

    # --- grid.js: per-chip buttons with counts ---
    def test_grid_js_renders_view_actions(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "renderViewActions" in resp.text

    def test_grid_js_copy_button_label(self, app_client: TestClient) -> None:
        """Counts in labels (decision #7): 'Copy N to…'."""
        resp = app_client.get("/grid.js")
        assert "to…" in resp.text

    def test_grid_js_delete_view_button_labels(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "to Folder…" in resp.text
        assert "to Trash" in resp.text

    def test_grid_js_posts_to_export_api(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "/api/export" in resp.text

    # --- grid.js: trash confirm (decision #8) ---
    def test_grid_js_trash_requires_confirm(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "confirm(" in resp.text
        assert "to Trash?" in resp.text

    # --- grid.js: destination picker — pywebview bridge + --web fallback ---
    def test_grid_js_uses_folder_picker_bridge(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "pick_folder" in resp.text

    def test_grid_js_has_browser_prompt_fallback(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "prompt(" in resp.text

    # --- grid.js: grid + tally + progress refresh after an export ---
    def test_grid_js_refreshes_after_export(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "refreshAfterExport" in resp.text

    # --- style.css ---
    def test_css_styles_view_actions(self, app_client: TestClient) -> None:
        resp = app_client.get("/style.css")
        assert "#view-actions" in resp.text

    def test_css_styles_action_buttons(self, app_client: TestClient) -> None:
        resp = app_client.get("/style.css")
        assert ".action-btn" in resp.text


class TestVerdictBadges:
    """Step 9 — verdict badge redesign (DECIDED 2026-06-27).

    Color tints replaced by corner icon badges (✓ green circle / ✕ red circle);
    rejects recede via grayscale. CSS-source anchors, Red phase first.
    """

    # --- Keep: ✓ in a filled green circle, no green tint overlay ---
    def test_css_keep_badge_has_check_glyph(self, app_client: TestClient) -> None:
        resp = app_client.get("/style.css")
        assert ".grid-tile.keep::after" in resp.text
        assert 'content: "✓"' in resp.text

    def test_css_keep_badge_is_filled_circle(self, app_client: TestClient) -> None:
        """Badge is a filled circle so it contrasts on any photo."""
        resp = app_client.get("/style.css")
        assert "border-radius: 50%" in resp.text  # circular badge geometry
        block = resp.text.split('content: "✓"', 1)[1].split("}", 1)[0]
        assert "#22c55e" in block  # filled green, not a bare colored glyph

    def test_css_green_tint_removed(self, app_client: TestClient) -> None:
        """The green tint overlay must be gone (badge replaces it)."""
        resp = app_client.get("/style.css")
        assert "rgba(34, 197, 94, 0.25)" not in resp.text

    # --- Delete: ✕ in a filled red circle, AND the photo recedes ---
    def test_css_delete_badge_has_cross_glyph(self, app_client: TestClient) -> None:
        resp = app_client.get("/style.css")
        assert ".grid-tile.delete::after" in resp.text
        assert 'content: "✕"' in resp.text

    def test_css_delete_badge_is_filled_circle(self, app_client: TestClient) -> None:
        resp = app_client.get("/style.css")
        assert "border-radius: 50%" in resp.text  # circular badge geometry
        block = resp.text.split('content: "✕"', 1)[1].split("}", 1)[0]
        assert "#ef4444" in block  # filled red

    def test_css_delete_thumb_recedes_grayscale(self, app_client: TestClient) -> None:
        """Reject treatment 'A' — grayscale + dim on the thumb (hue-neutral)."""
        resp = app_client.get("/style.css")
        rule = resp.text.split(".grid-tile.delete .grid-thumb", 1)[1]
        block = rule.split("}", 1)[0]
        assert "grayscale(" in block
        assert "opacity" in block

    def test_css_red_tint_removed(self, app_client: TestClient) -> None:
        """The red tint overlay must be gone (badge + grayscale replace it)."""
        resp = app_client.get("/style.css")
        assert "rgba(239, 68, 68, 0.35)" not in resp.text


class TestExportToast:
    """Export feedback toast — the user must see that a copy/move/trash ran.

    In-flight the toast shows "Copying N photos…" (sticky); on success it shows
    "Copied N photos to <dest>" and auto-hides. Errors keep the blocking
    alert() path. Source anchors, Red phase first; feel verified manually.
    """

    def test_grid_home_has_toast_element(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'id="toast"' in resp.text

    def test_grid_js_has_show_toast_fn(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "showToast" in resp.text

    def test_grid_js_shows_in_flight_state(self, app_client: TestClient) -> None:
        """Sticky toast while the POST is in flight ("Copying…" etc.)."""
        resp = app_client.get("/grid.js")
        assert "Copying" in resp.text

    def test_grid_js_shows_completion_message(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "Copied" in resp.text
        assert "Moved" in resp.text

    def test_grid_js_disables_buttons_while_in_flight(self, app_client: TestClient) -> None:
        """No double-fire: action buttons disabled until the export returns."""
        resp = app_client.get("/grid.js")
        assert "setViewActionsEnabled(false)" in resp.text

    def test_css_styles_toast(self, app_client: TestClient) -> None:
        resp = app_client.get("/style.css")
        assert "#toast" in resp.text


class TestLibraryPathDisplay:
    """The grid topbar shows which photo folder is open (per-folder libraries).

    grid.js fetches GET /api/library on boot and fills #library-path with the
    active folder's path; hidden when the fetch fails (legacy mode).
    """

    def test_grid_home_has_library_path_element(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.html")
        assert 'id="library-path"' in resp.text

    def test_grid_js_fetches_library(self, app_client: TestClient) -> None:
        resp = app_client.get("/grid.js")
        assert "/api/library" in resp.text

    def test_css_styles_library_path(self, app_client: TestClient) -> None:
        resp = app_client.get("/style.css")
        assert "#library-path" in resp.text

    def test_grid_js_shows_folder_name_not_full_path(self, app_client: TestClient) -> None:
        """The topbar shows the folder *name* (like the landing screen);
        the full path only appears in the hover title."""
        resp = app_client.get("/grid.js")
        assert "$path.textContent = data.name" in resp.text
        assert "$path.title = data.path" in resp.text
