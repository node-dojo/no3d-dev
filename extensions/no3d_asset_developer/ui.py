"""
No3d Asset Developer — UI panels and menus.

Asset Browser context menu, export panel, cleanup panel, and N-panel dev notes.
"""
from . import shortcut_operators

import logging

import time

import bpy
from bpy.types import Menu, Panel

from . import aspect_overlay
from . import library_background
from . import editor_screenshot
from . import header_screenshots  # noqa: F401  (operators registered separately)
from . import viewport_format
from . import wip_sync, revision_ui
from . import public_library
from .notes import note_manager

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Asset Browser menu & panels
# ---------------------------------------------------------------------------

class NO3D_MT_asset_export_menu(Menu):
    """NO3D Export Tools submenu"""
    bl_label = "NO3D Export Tools"
    bl_idname = "NO3D_MT_asset_export_menu"

    def draw(self, context):
        layout = self.layout
        layout.operator(
            shortcut_operators.operator_id("asset.export_active_no3d"),
            text="Export Active Asset",
            icon='EXPORT',
        )
        layout.operator(
            shortcut_operators.operator_id("asset.export_all_no3d"),
            text="Export All Assets",
            icon='EXPORT',
        )
        layout.separator()
        layout.operator(
            shortcut_operators.operator_id("asset.export_thumbnails_only_no3d"),
            text="Export Thumbnails Only",
            icon='IMAGE_DATA',
        )


# ---------------------------------------------------------------------------
# v3.0 — Method-selectable extraction panel (View3D N-panel)
# ---------------------------------------------------------------------------

def _draw_extract_v3(self, context):
    """Shared draw body for the No3d Asset Manager v3 panel.

    Layout (top → bottom):
      1. Sync All Now button (scale_y 1.2)
      2. Recents box (only when WIP folder is set)
      3. WIP Auto-Sync section (folder + 3 checkboxes + status)
      4. Extract Active Asset button (scale_y 1.3)
      5. Extract Selected Assets button (scale_y 1.3)

    Extraction Method dropdown is hidden — the property still exists in
    WindowManager (read by operators / wip_sync), defaulting to Method B.

    Registered on multiple space types (3D Viewport, Asset Browser) so the
    same panel appears wherever you happen to be working.
    """
    layout = self.layout
    wm = context.window_manager

    # Extraction method is hidden from the UI — Method B (Datablock Write) is the
    # sole exposed pipeline. Method A (Template Append) is retained in code and can
    # be re-enabled via `wm.no3d_extraction_method = 'TEMPLATE_APPEND'` in the console.
    wip_folder_set = bool(wip_sync.get_wip_folder())

    # 1. Sync All Now (outside the WIP box, no header above it)
    sync_row = layout.row()
    sync_row.scale_y = 1.2
    sync_row.operator(
        shortcut_operators.operator_id("asset.sync_wip_all_no3d"),
        text="Sync All Now",
        icon='FILE_REFRESH',
    )

    # Extraction actions are a compact pair directly under Sync All.
    extract_row = layout.row(align=True)
    extract_row.operator(shortcut_operators.operator_id("asset.extract_v3_active_no3d"), text="Extract Active", icon='EXPORT')
    extract_row.operator(shortcut_operators.operator_id("asset.extract_v3_all_no3d"), text="Extract Selected", icon='PACKAGE')

    if context.area.ui_type == 'ASSETS':
        archive = layout.row()
        archive.operator_context = 'INVOKE_DEFAULT'
        archive.operator("asset.no3d_archive_asset", icon='FILE_FOLDER')
        library_background.draw(layout, context)
    revision_ui.controls(layout, context)

    # WIP folder stays visible; its behavioral settings are tucked away.
    wip_box = layout.box()
    wip_box.label(text="WIP Library", icon='FILE_FOLDER')
    wip_box.prop(context.scene, "no3d_wip_use_file_folder")
    if context.scene.no3d_wip_use_file_folder:
        wip_box.prop(context.scene, "no3d_wip_file_folder", text="Folder")
    else:
        wip_box.prop(wm, "no3d_wip_folder", text="Folder")

    if wip_sync.get_wip_folder() != wip_sync.configured_wip_folder():
        wip_box.label(text='Local autosave · ' + wip_sync.get_wip_folder(), icon='FILE_FOLDER')
    if not wip_folder_set:
        warn = wip_box.box()
        warn.alert = True
        warn.label(text="Set folder to enable auto-sync", icon='ERROR')
    auto_header = wip_box.row(align=True)
    auto_header.prop(
        wm, "no3d_show_auto_sync", text="Auto-Sync Settings",
        icon='TRIA_DOWN' if wm.no3d_show_auto_sync else 'TRIA_RIGHT', emboss=False,
    )
    if wm.no3d_show_auto_sync:
        toggles = wip_box.column(align=True)
        toggles.prop(wm, "no3d_wip_auto_mark")
        toggles.prop(wm, "no3d_wip_auto_save")
        toggles.prop(wm, "no3d_wip_auto_rename")
        addon = context.preferences.addons.get(__package__)
        if addon:
            toggles.prop(addon.preferences, "history_minutes")

        status = wip_sync.get_status()
        if status.get("msg"):
            ago = max(0, int(time.time() - status.get("ts", 0)))
            wip_box.label(text=f"{status['msg']} ({ago}s ago)", icon='INFO')

    # Short combined activity list from both configured libraries.
    recents_box = layout.box()
    header = recents_box.row(align=True)
    header.label(text="Recent Assets", icon='SORTTIME')
    header.prop(wm, "no3d_wip_recent_count", text="")
    limit = int(getattr(wm, "no3d_wip_recent_count", 3))
    combined = []
    if wip_folder_set:
        combined.extend((mtime, "WIP", name, "wip") for name, mtime in wip_sync.list_recent_folders(limit))
    public_name = public_library.library_name()
    combined.extend((mtime, public_name, name, "public") for name, _path, mtime in public_library.list_recent_public_updates()[:limit])
    combined.sort(key=lambda item: item[0], reverse=True)
    for mtime, source, name, kind in combined[:limit]:
        row = recents_box.row(align=True)
        row.label(text=source)
        if kind == "wip":
            op = row.operator(shortcut_operators.operator_id("asset.open_wip_folder_no3d"), text=name, icon='FILE_FOLDER', emboss=False)
            op.folder_name = name
        else:
            product = next((item for item in public_library.list_recent_public_updates() if item[0] == name), None)
            op = row.operator(shortcut_operators.operator_id("no3d.open_public_product_folder"), text=name, icon='FILE_FOLDER', emboss=False)
            op.path = product[1] if product else ""
        row.label(text=public_library.elapsed_label(mtime))
    if not combined:
        recents_box.label(text="No recent assets", icon='INFO')

    # Longer scrollable public-only history.
    public_library.refresh_recent_public_items(context)
    updates_box = layout.box()
    updates_header = updates_box.row(align=True)
    updates_header.prop(
        wm, "no3d_show_public_updates", text="Recent Public Updates",
        icon='TRIA_DOWN' if wm.no3d_show_public_updates else 'TRIA_RIGHT', emboss=False,
    )
    if wm.no3d_show_public_updates:
        updates_box.template_list(
            "NO3D_UL_public_updates", "", wm, "no3d_public_recent_items",
            wm, "no3d_public_recent_index", rows=5,
        )

    obsidian_box = layout.box()
    obsidian_header = obsidian_box.row(align=True)
    obsidian_header.prop(
        wm, "no3d_show_obsidian_links", text="Obsidian",
        icon='TRIA_DOWN' if wm.no3d_show_obsidian_links else 'TRIA_RIGHT', emboss=False,
    )
    if wm.no3d_show_obsidian_links:
        op = obsidian_box.operator(shortcut_operators.operator_id("no3d.open_obsidian_bookmark"), text="Open NO3D Library Vault", icon='FILE_FOLDER')
        op.bookmark = "vault"
        for bookmark, label in (
            ("workbench", "Product Editing Workbench"),
            ("workflow", "Product Catalog Workflow"),
            ("add", "Quick Guide: Add Product"),
            ("edit", "Quick Guide: Edit Product"),
        ):
            op = obsidian_box.operator(shortcut_operators.operator_id("no3d.open_obsidian_bookmark"), text=label, icon='LINKED')
            op.bookmark = bookmark

    # Public-library actions are separate from WIP autosync by design.
    public_box = layout.box()
    public_header = public_box.row(align=True)
    public_header.label(text=public_name, icon='WORLD')
    asset = public_library._active_asset(context)
    linked = public_library._linked_product(asset) if asset else None
    if not asset:
        public_box.label(text="Select a marked asset", icon='INFO')
    elif not linked:
        public_box.label(text=f"{asset.name}: WIP only")
        if public_library.wip_sync.node_versions.eligible(asset):
            public_box.operator("no3d.update_existing_member_product", icon='FILE_REFRESH')
        public_box.operator(shortcut_operators.operator_id("no3d.promote_public_draft"), icon='PACKAGE')
    else:
        product_title = linked.get('title', asset.name)
        identity = public_box.row(align=True)
        identity.label(text=product_title, icon='ASSET_MANAGER')
        identity.label(text=linked.get('status', 'draft'))
        if linked.get('status', 'draft') == 'draft':
            public_box.operator(shortcut_operators.operator_id("no3d.activate_public_product"), icon='CHECKMARK')
        member = linked.get('dashboard', {}).get('member_update')
        if member:
            public_box.label(text=asset.name, icon='NODETREE')
            icon = public_library.staged_icon(linked)
            if icon:
                public_box.template_icon(icon_value=icon, scale=4)
            public_box.label(text=member['blend'], icon='FILE_BLEND')
            public_box.label(text=member['thumbnail'], icon='IMAGE_DATA')
            public_box.operator("no3d.update_existing_member_product", text="Stage Current Revision", icon='FILE_REFRESH')
        notes = public_box.box().column(align=True)
        notes.label(text="Next release notes")
        pending = linked.get("pending_changelog") or []
        if pending:
            preview = str(pending[-1]).splitlines()
            for line in preview[:3]:
                notes.label(text=line[:80], icon='TIME')
        else:
            notes.label(text="No pending release note", icon='INFO')
        notes.operator(shortcut_operators.operator_id("no3d.edit_release_notes"), icon='TEXT')

        history = public_box.box().column(align=True)
        history.label(text="Published changelog")
        changelog = linked.get("changelog") or []
        if changelog:
            for entry in reversed(changelog[-3:]):
                if isinstance(entry, dict):
                    version = entry.get("version", "")
                    entry_date = entry.get("date", "")
                    description = entry.get("description") or entry.get("changes") or ""
                    heading = " · ".join(value for value in (version, entry_date) if value)
                    if heading:
                        history.label(text=heading, icon='PRESET')
                    for line in str(description).splitlines()[:2]:
                        history.label(text=line[:80], icon='DOT')
                else:
                    history.label(text=str(entry)[:80], icon='DOT')
        else:
            history.label(text="No published entries yet", icon='INFO')

        public_box.operator(shortcut_operators.operator_id("no3d.preview_public_update"), text="Review Update", icon='VIEWZOOM')
        reviewed_product = getattr(wm, "no3d_public_publish_product", "")
        if getattr(wm, "no3d_public_publish_plan", "") and reviewed_product == linked["handle"]:
            public_box.label(text=f"Reviewed: {product_title}", icon='PACKAGE')
            publish = public_box.row()
            publish.alert = True
            publish.operator(shortcut_operators.operator_id("no3d.publish_public_update"), text="Publish This Product", icon='URL')
        elif getattr(wm, "no3d_public_publish_plan", ""):
            public_box.label(text=f"Reviewed plan belongs to {reviewed_product or 'another product'}", icon='ERROR')
    public_status = getattr(wm, "no3d_public_status", "")
    if 'doppler' in public_status.lower() or 'publishing credentials' in public_status.lower():
        public_box.operator("no3d.connect_publishing", icon='URL')
    public_box.label(text=public_status, icon='INFO')



class NO3D_PT_extract_v3(Panel):
    """3D Viewport N-panel."""
    bl_label = "No3d Asset Manager v3.5 Beta"
    bl_idname = "NO3D_PT_extract_v3"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    draw = _draw_extract_v3


class NO3D_PT_extract_v3_assetbrowser(Panel):
    """Same panel, mounted in the Asset Browser's right TOOL_PROPS column."""
    bl_label = "No3d Asset Manager v3.5 Beta"
    bl_idname = "NO3D_PT_extract_v3_assetbrowser"
    bl_space_type = 'FILE_BROWSER'
    bl_region_type = 'TOOL_PROPS'
    bl_category = "NO3D Dev"

    @classmethod
    def poll(cls, context):
        # Only show in Asset Browser mode, not regular File Browser.
        sd = getattr(context.space_data, "browse_mode", None)
        return sd == 'ASSETS' if sd is not None else True

    draw = _draw_extract_v3


# ---------------------------------------------------------------------------
# Dev Notes panel (Phase 3) — View3D N-panel
# ---------------------------------------------------------------------------

class NO3D_PT_dev_notes(Panel):
    """Quick developer notes panel in the 3D Viewport sidebar"""
    bl_label = "Dev Notes"
    bl_idname = "NO3D_PT_dev_notes"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager

        # Determine asset context
        asset_name = "Global"
        if hasattr(context, 'active_object') and context.active_object:
            obj = context.active_object
            if hasattr(obj, 'asset_data') and obj.asset_data:
                asset_name = obj.name

        # Context label
        box = layout.box()
        box.label(text=f"Asset: {asset_name}", icon='ASSET_MANAGER')

        # Input
        layout.separator()
        row = layout.row(align=True)
        row.prop(wm.no3d_note_input, "text", text="")
        row.operator(shortcut_operators.operator_id("no3d.add_dev_note"), text="", icon='ADD')

        # Notes list
        notes = note_manager.get_notes(asset_name)
        if notes:
            layout.separator()
            box = layout.box()
            box.label(text=f"Notes ({len(notes)}):", icon='TEXT')
            col = box.column(align=True)
            for timestamp, text in notes:
                col.label(text=f"[{timestamp}] {text}")

            layout.separator()
            layout.operator(shortcut_operators.operator_id("no3d.clear_dev_notes"), text="Clear Notes", icon='X')
        else:
            layout.label(text="No notes yet", icon='INFO')

        # Show all assets with notes
        all_names = note_manager.get_all_asset_names()
        other_names = [n for n in all_names if n != asset_name]
        if other_names:
            layout.separator()
            box = layout.box()
            box.label(text="Other assets with notes:", icon='OUTLINER_OB_GROUP_INSTANCE')
            for name in other_names:
                count = len(note_manager.get_notes(name))
                box.label(text=f"  {name} ({count})")


# ---------------------------------------------------------------------------
# Context menu draw functions
# ---------------------------------------------------------------------------

def draw_asset_browser_context_menu(self, context):
    """Add NO3D export options to Asset Browser context menu."""
    layout = self.layout
    layout.separator()
    layout.operator(
        shortcut_operators.operator_id("asset.open_location_no3d"),
        text="Open File Location",
        icon='FILE_FOLDER',
    )
    layout.operator("wm.no3d_open_asset_file_browser", icon='FILE_FOLDER')
    layout.operator("wm.no3d_reveal_asset_blend_file", icon='FILE')
    archive = layout.row()
    archive.operator_context = 'INVOKE_DEFAULT'
    archive.operator("asset.no3d_archive_asset", icon='FILE_FOLDER')
    layout.separator()
    layout.menu("NO3D_MT_asset_export_menu", text="NO3D Export Tools", icon='TOOL_SETTINGS')


def draw_asset_browser_details_panel(self, context):
    """Add button to Asset Browser details panel."""
    if hasattr(context, 'id') and context.id:
        asset = context.id
        if hasattr(asset, 'asset_data') and asset.asset_data:
            layout = self.layout
            layout.separator()
            row = layout.row()
            row.scale_y = 1.2
            row.operator(
                shortcut_operators.operator_id("asset.open_location_no3d"),
                text="Open File Location",
                icon='FILE_FOLDER',
            )


# ---------------------------------------------------------------------------
# 3D Viewport — Screenshot panel
# ---------------------------------------------------------------------------

class NO3D_PT_viewport_screenshot(Panel):
    """Capture transparent PNGs of the 3D viewport."""
    bl_label = "Viewport Captures"
    bl_idname = "NO3D_PT_viewport_screenshot"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None

        col = layout.column(align=True)
        if prefs is not None:
            col.prop(prefs, "viewport_capture_path", text="Destination")
            col.prop(prefs, "viewport_capture_clipboard", text="Clipboard")
            row = col.row()
            row.enabled = prefs.viewport_capture_method == 'RENDER_OPENGL'
            row.prop(prefs, "viewport_capture_transparent", text="Force Film Transparency")

        # Capture method dropdown + tradeoff hints + multiplier
        if prefs is not None:
            layout.separator()
            method_box = layout.box()
            method_box.label(text="Capture Method:", icon='RESTRICT_RENDER_OFF')
            method_box.prop(prefs, "viewport_capture_method", text="")

            method = prefs.viewport_capture_method

            # Multiplier — disabled for screen-pixel-only methods
            mult_row = method_box.row(align=True)
            mult_row.enabled = method not in {"SCREEN_CAPTURE", "WORLD_SWAP_DIFF"}
            mult_row.prop(prefs, "viewport_capture_resolution_multiplier", slider=True)

            # Per-method tradeoff hint
            hint = method_box.column(align=True)
            hint.scale_y = 0.85
            if method == "RENDER_OPENGL":
                hint.label(text="Alpha: film toggle   Gizmos: no   Multiplier: yes", icon='INFO')
                hint.label(text="Sharp Solid-mode render. Default.")
            elif method == "OFFSCREEN_SOLID":
                hint.label(text="Alpha: yes  Gizmos: no   Multiplier: yes", icon='INFO')
                hint.label(text="Forces Solid shading.")
            elif method == "OFFSCREEN_MATERIAL":
                hint.label(text="Alpha: yes  Gizmos: no   Multiplier: yes", icon='INFO')
                hint.label(text="Uses current shading; HDRI visible.")
                hint.label(text="Glass/transmissive may have alpha holes.")
            elif method == "SCREEN_CAPTURE":
                hint.label(text="Alpha: no   Gizmos: yes  Multiplier: native", icon='INFO')
                hint.label(text="Crops the full-window screenshot.")
            elif method == "CRYPTOMATTE_OFFSCREEN_MASK":
                hint.label(text="Alpha: yes  Gizmos: yes  Multiplier: yes", icon='INFO')
                hint.label(text="Two-pass: solid-white mask + screen RGB.")
            elif method == "WORLD_SWAP_DIFF":
                hint.label(text="Alpha: yes  Gizmos: yes  Multiplier: native", icon='INFO')
                hint.label(text="Magenta/green diff matte.")
                hint.label(text="Falls back if world has no 'Solid Color'.")

        layout.separator()

        col = layout.column(align=True)
        col.scale_y = 1.3
        col.operator(
            shortcut_operators.operator_id("no3d.viewport_screenshot_visible"),
            text="Capture Visible Area",
            icon='IMAGE_DATA',
        )
        col.operator(
            shortcut_operators.operator_id("no3d.viewport_screenshot_region"),
            text="Capture Region…",
            icon='SELECT_SET',
        )
        col.operator(
            shortcut_operators.operator_id("no3d.viewport_screenshot_thumbnail"),
            text="Capture Thumbnail…",
            icon='IMAGE_REFERENCE',
        )

        if prefs is not None:
            layout.separator()
            layout.prop(prefs, "viewport_screenshot_keep_gizmos")
            row = layout.row(align=True)
            row.label(text="Thumbnail margin:")
            row.prop(prefs, "thumbnail_margin", text="", slider=True)




# ---------------------------------------------------------------------------
# 3D Viewport — Paste Clipboard as Plane
# ---------------------------------------------------------------------------

class NO3D_PT_paste_clipboard(Panel):
    """Paste a clipboard image as a textured plane in the 3D viewport."""
    bl_label = "Paste Clipboard as Plane"
    bl_idname = "NO3D_PT_paste_clipboard"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None

        if prefs is not None:
            row = layout.row(align=True)
            row.label(text="Long edge:")
            row.prop(prefs, "paste_plane_long_edge_mm", text="")

        col = layout.column(align=True)
        col.scale_y = 1.3
        col.operator(
            shortcut_operators.operator_id("no3d.paste_clipboard_plane"),
            text="Paste Clipboard as Plane",
            icon='IMAGE_REFERENCE',
        )
        col.operator(
            shortcut_operators.operator_id("no3d.orient_z_to_viewport"),
            text="Orient Selected Z to Viewport",
            icon='ORIENTATION_VIEW',
        )



# ---------------------------------------------------------------------------
# 3D Viewport — Editor (any-area) Screenshot panel
# ---------------------------------------------------------------------------


class NO3D_PT_editor_screenshot(Panel):
    """Capture any single editor area as a clean PNG."""
    bl_label = "Interface Captures"
    bl_idname = "NO3D_PT_editor_screenshot"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None

        if prefs is not None:
            layout.prop(prefs, "interface_capture_path", text="Destination")
            layout.prop(prefs, "interface_capture_clipboard", text="Clipboard")
        layout.separator()
        col = layout.column(align=True)
        col.label(text="Pick an editor:")
        editors = list(editor_screenshot.list_visible_editors())
        if not editors:
            col.label(text="No editors found", icon='ERROR')
        else:
            for token, label, _, _, _, _, _ in editors:
                row = col.row(align=True)
                row.alignment = 'LEFT'
                op = row.operator(
                    shortcut_operators.operator_id("no3d.editor_screenshot"),
                    text=label,
                    icon='WINDOW',
                )
                op.area_token = token

        layout.separator()

        if prefs is not None:
            box = layout.box()
            box.prop(prefs, "editor_capture_round_corners")
            row = box.row()
            row.enabled = prefs.editor_capture_round_corners
            row.prop(prefs, "editor_capture_corner_radius", slider=True)




# ---------------------------------------------------------------------------
# 3D Viewport — Match-to-Preset panel
# ---------------------------------------------------------------------------


def _gcd(a, b):
    while b:
        a, b = b, a % b
    return max(1, a)


class NO3D_PT_viewport_format(Panel):
    """Resize the Blender window to a content-format aspect ratio."""
    bl_label = "Viewport Format"
    bl_idname = "NO3D_PT_viewport_format"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    def draw(self, context):
        layout = self.layout
        win = context.window
        screen = win.screen

        # Show the active 3D viewport's current dims + aspect
        area = context.area if context.area and context.area.type == 'VIEW_3D' else None
        if area is None:
            v3ds = [a for a in screen.areas if a.type == 'VIEW_3D']
            v3ds.sort(key=lambda a: a.width * a.height, reverse=True)
            area = v3ds[0] if v3ds else None

        info = layout.box()
        if area is not None:
            cur_w = int(area.width)
            cur_h = int(area.height)
            g = _gcd(cur_w, cur_h)
            info.label(text="Active viewport size:", icon='WINDOW')
            info.label(text=f"  {cur_w} x {cur_h}  ({cur_w // g}:{cur_h // g})")
        else:
            info.label(text="No 3D viewport in this workspace", icon='ERROR')

        layout.separator()
        col = layout.column(align=True)
        col.scale_y = 1.2
        col.label(text="Reshape viewport to aspect:")
        for key, label, _desc, _aw, _ah in viewport_format.PRESETS:
            op = col.operator(
                shortcut_operators.operator_id("no3d.apply_viewport_preset"),
                text=label,
                icon='OUTPUT',
            )
            op.preset = key

        layout.separator()
        sub = layout.column(align=True)
        sub.scale_y = 0.85
        sub.label(text="Reshapes one 3D viewport area in place.", icon='INFO')
        sub.label(text="Neighbors absorb the change. Window stays put.")


# ---------------------------------------------------------------------------
# 3D Viewport — Aspect Overlay panel
# ---------------------------------------------------------------------------


class NO3D_PT_aspect_overlay(Panel):
    """Toggle and configure the screen-space aspect-ratio overlay."""
    bl_label = "Aspect Overlay"
    bl_idname = "NO3D_PT_aspect_overlay"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    def draw(self, context):
        aspect_overlay.draw_aspect_overlay_section(self.layout, context)


# ---------------------------------------------------------------------------
# Node Editor — Screenshot panel
# ---------------------------------------------------------------------------

class NO3D_PT_node_screenshot(Panel):
    """Capture transparent PNGs of the node editor."""
    bl_label = "Node Screenshot"
    bl_idname = "NO3D_PT_node_screenshot"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None

        col = layout.column(align=True)
        if prefs is not None:
            col.label(text="Output folder:")
            col.prop(prefs, "node_screenshot_path", text="")
            if not (prefs.node_screenshot_path or "").strip():
                blend = bpy.data.filepath
                fallback = (
                    "Current .blend folder" if blend
                    else "~/Downloads (no .blend saved)"
                )
                col.label(text=f"→ {fallback}", icon='INFO')

        layout.separator()

        col = layout.column(align=True)
        col.scale_y = 1.3
        col.operator(
            shortcut_operators.operator_id("no3d.node_screenshot_visible"),
            text="Capture Visible Area",
            icon='IMAGE_DATA',
        )
        col.operator(
            shortcut_operators.operator_id("no3d.node_screenshot_region"),
            text="Capture Region…",
            icon='SELECT_SET',
        )
        col.operator(
            shortcut_operators.operator_id("no3d.node_screenshot_thumbnail"),
            text="Capture Thumbnail…",
            icon='IMAGE_REFERENCE',
        )

        if prefs is not None:
            layout.separator()
            col = layout.column(align=True)
            col.prop(prefs, "node_render_margin", slider=True)
            col.prop(prefs, "node_render_resolution")

        layout.separator()
        layout.label(text="Saves transparent PNG, copies to clipboard.", icon='INFO')


# ---------------------------------------------------------------------------
# Header screenshot buttons — appended to editor header types
# ---------------------------------------------------------------------------

def draw_view3d_header_screenshot(self, context):
    layout = self.layout
    # N-panel button first (left of the area-screenshot button).
    layout.operator(shortcut_operators.operator_id("no3d.viewport_npanel_screenshot"), text="", icon='EVENT_N')
    layout.operator(shortcut_operators.operator_id("no3d.header_area_screenshot"), text="", icon='CAMERA_DATA')


def draw_outliner_header_screenshot(self, context):
    layout = self.layout
    layout.operator(shortcut_operators.operator_id("no3d.header_area_screenshot"), text="", icon='CAMERA_DATA')


def draw_properties_header_screenshot(self, context):
    layout = self.layout
    layout.operator(shortcut_operators.operator_id("no3d.header_area_screenshot"), text="", icon='CAMERA_DATA')


def draw_file_header_screenshot(self, context):
    # FILEBROWSER_HT_header serves the File Browser, the Asset Browser, AND
    # transient file-select popups, and it draws in more than one region.
    # Only draw the button in the main header region, and skip the temporary
    # file-select dialogs (those have no persistent area worth capturing).
    region = getattr(context, "region", None)
    if region is not None and region.type != 'HEADER':
        return
    area = getattr(context, "area", None)
    if area is None or area.type != 'FILE_BROWSER':
        return
    self.layout.operator(shortcut_operators.operator_id("no3d.header_area_screenshot"), text="", icon='CAMERA_DATA')


def draw_node_header_screenshot(self, context):
    layout = self.layout
    layout.operator(shortcut_operators.operator_id("no3d.header_area_screenshot"), text="", icon='CAMERA_DATA')


# (header_type_name, draw_function) pairs — appended on register, removed on
# unregister. Each is wrapped in try/except so a missing class doesn't take
# down the whole registration.
_HEADER_APPENDS = (
    ("VIEW3D_HT_header", draw_view3d_header_screenshot),
    ("OUTLINER_HT_header", draw_outliner_header_screenshot),
    ("PROPERTIES_HT_header", draw_properties_header_screenshot),
    # Blender 5.x renamed the file/asset browser header to FILEBROWSER_HT_header
    # (the old FILE_HT_header no longer exists). This single header serves both
    # the File Browser and the Asset Browser, so one entry covers both.
    ("FILEBROWSER_HT_header", draw_file_header_screenshot),
    ("NODE_HT_header", draw_node_header_screenshot),
)

# Names of header types that successfully had their draw fn appended — used
# at unregister time so we only attempt to remove what we actually added.
_appended_headers = []


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

_classes = (
    NO3D_MT_asset_export_menu,
    NO3D_PT_extract_v3,
    NO3D_PT_extract_v3_assetbrowser,
    NO3D_PT_dev_notes,
    NO3D_PT_node_screenshot,
    NO3D_PT_viewport_screenshot,
    NO3D_PT_editor_screenshot,
    # NO3D_PT_viewport_format intentionally disabled — class kept for re-enable.
    NO3D_PT_aspect_overlay,
    NO3D_PT_paste_clipboard,
)

# Menu types to try for context menu appending (varies by Blender version)
_CONTEXT_MENU_TYPES = (
    "ASSETBROWSER_MT_context_menu",
    "ASSETBROWSER_MT_asset",
    "ASSETBROWSER_MT_asset_context_menu",
)

_DETAILS_PANEL_TYPES = (
    "ASSETBROWSER_PT_asset_details",
    "ASSETBROWSER_PT_sidebar",
)

_appended_context_menu = None
_appended_details_panel = None


def register():
    global _appended_context_menu, _appended_details_panel

    for cls in _classes:
        bpy.utils.register_class(cls)

    # Append to Asset Browser context menu
    for name in _CONTEXT_MENU_TYPES:
        menu_cls = getattr(bpy.types, name, None)
        if menu_cls is not None:
            try:
                menu_cls.append(draw_asset_browser_context_menu)
                _appended_context_menu = name
                break
            except Exception as exc:
                log.warning("Could not append to %s: %s", name, exc)
    else:
        log.warning("Could not find Asset Browser context menu to append to")

    # Append to Asset Browser details panel
    for name in _DETAILS_PANEL_TYPES:
        panel_cls = getattr(bpy.types, name, None)
        if panel_cls is not None:
            try:
                panel_cls.append(draw_asset_browser_details_panel)
                _appended_details_panel = name
                break
            except Exception as exc:
                log.warning("Could not append to %s: %s", name, exc)
    else:
        log.warning("Could not find Asset Browser details panel to append to")

    # Append screenshot buttons to editor headers. Each append is isolated so
    # a single missing header class doesn't take down the rest.
    _appended_headers.clear()
    for header_name, draw_fn in _HEADER_APPENDS:
        header_cls = getattr(bpy.types, header_name, None)
        if header_cls is None:
            log.warning("Header type %s not found — skipping screenshot button", header_name)
            continue
        try:
            header_cls.append(draw_fn)
            _appended_headers.append((header_name, draw_fn))
        except Exception as exc:
            log.warning("Could not append screenshot button to %s: %s", header_name, exc)


def unregister():
    global _appended_context_menu, _appended_details_panel

    # Remove header screenshot button appends
    for header_name, draw_fn in list(_appended_headers):
        header_cls = getattr(bpy.types, header_name, None)
        if header_cls is not None:
            try:
                header_cls.remove(draw_fn)
            except ValueError:
                pass
    _appended_headers.clear()

    # Remove context menu append
    if _appended_context_menu:
        menu_cls = getattr(bpy.types, _appended_context_menu, None)
        if menu_cls is not None:
            try:
                menu_cls.remove(draw_asset_browser_context_menu)
            except ValueError:
                pass
        _appended_context_menu = None

    # Remove details panel append
    if _appended_details_panel:
        panel_cls = getattr(bpy.types, _appended_details_panel, None)
        if panel_cls is not None:
            try:
                panel_cls.remove(draw_asset_browser_details_panel)
            except ValueError:
                pass
        _appended_details_panel = None

    for cls in reversed(_classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
