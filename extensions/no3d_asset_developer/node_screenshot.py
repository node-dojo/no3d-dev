"""Transparent Node Editor screenshots and square asset thumbnails."""

import datetime
import logging
import math
import os
import subprocess
import sys
import tempfile

import bpy
import gpu
import numpy as np
from bpy.types import Operator
from gpu_extras.batch import batch_for_shader

from . import capture_thumbnail

log = logging.getLogger(__name__)

DEFAULT_MARGIN_PERCENT = 3.0
DEFAULT_RESOLUTION = 512

# Two key colors, picked to be far apart in RGB so background pixels
# always change between shots while node pixels stay identical.
KEY_A_RGB = (1.0, 0.0, 1.0)   # magenta
KEY_B_RGB = (0.0, 1.0, 0.0)   # pure green
# Pixel-level threshold for "did this pixel change between shots?".
# 0..1 floats; ~12/255 is a comfortable margin above LCD/JPEG-style noise
# while still rejecting AA fringe ambiguity.
DIFF_THRESHOLD = 12.0 / 255.0


# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------

def _resolve_output_dir(context) -> str:
    """Resolve output directory: pref → .blend folder → ~/Downloads."""
    addon = context.preferences.addons.get(__package__)
    pref_path = ""
    if addon and hasattr(addon, "preferences"):
        pref_path = (addon.preferences.node_screenshot_path or "").strip()
    if pref_path:
        if pref_path.startswith("//") and not bpy.data.filepath:
            return os.path.join(os.path.expanduser("~/Downloads"), pref_path[2:])
        return bpy.path.abspath(pref_path)
    blend = bpy.data.filepath
    if blend:
        return os.path.dirname(blend)
    return os.path.expanduser("~/Downloads")


def _build_filename(node_tree_name: str) -> str:
    safe = "".join(c if c.isalnum() or c in "._- " else "_" for c in node_tree_name)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return f"{safe}_{stamp}.png"


# ---------------------------------------------------------------------------
# Theme swap
# ---------------------------------------------------------------------------

def _backup_theme(context) -> dict:
    ne = context.preferences.themes[0].node_editor
    return {
        "back": tuple(ne.space.back),
        "grid": tuple(ne.grid),
        "grid_levels": ne.grid_levels,
    }


def _apply_key_theme(context, key_rgb: tuple):
    ne = context.preferences.themes[0].node_editor
    ne.space.back = key_rgb
    ne.grid = key_rgb
    ne.grid_levels = 0


def _restore_theme(context, backup: dict):
    ne = context.preferences.themes[0].node_editor
    ne.space.back = backup["back"]
    ne.grid = backup["grid"]
    ne.grid_levels = backup["grid_levels"]


# ---------------------------------------------------------------------------
# Capture
# ---------------------------------------------------------------------------

def _full_window_screenshot(filepath: str):
    """Full-window screenshot. Only path that flushes the framebuffer reliably."""
    bpy.ops.screen.screenshot(filepath=filepath)


def _read_png_to_array(filepath: str) -> np.ndarray:
    """Load a PNG via Blender's image API as float RGBA, shape (H, W, 4)."""
    img = bpy.data.images.load(filepath, check_existing=False)
    try:
        w, h = img.size
        if w == 0 or h == 0:
            raise RuntimeError(f"loaded image has zero size: {filepath}")
        arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
        # Blender stores rows bottom-up; flip to top-down so pixel (0,0) is top-left
        arr = np.flipud(arr).copy()
        return arr  # values in 0..1
    finally:
        bpy.data.images.remove(img)


def _write_array_to_png(arr: np.ndarray, filepath: str, *, display_rgb=False):
    """Write a (H, W, 4) float RGBA array (0..1) as PNG via Blender."""
    h, w, _ = arr.shape
    img = bpy.data.images.new(
        name=os.path.basename(filepath),
        width=w,
        height=h,
        alpha=True,
    )
    try:
        img.alpha_mode = 'STRAIGHT'
        if display_rgb:
            # UI framebuffer bytes are already display encoded.
            img.colorspace_settings.name = 'Non-Color'
        img.filepath_raw = filepath
        img.file_format = 'PNG'
        img.pixels.foreach_set(np.ascontiguousarray(arr[::-1], dtype=np.float32).ravel())
        img.save()
    finally:
        bpy.data.images.remove(img)


def _difference_matte(
    shot_a: np.ndarray,
    shot_b: np.ndarray,
    threshold: float = DIFF_THRESHOLD,
) -> np.ndarray:
    """Two-shot difference matte.

    A pixel is "node content" if it is identical (within threshold) in both
    shots. A pixel that changed between shots is "background." The shots
    must have been taken with different background-fill colors but otherwise
    identical UI state.

    Returns RGBA float (0..1) where:
      - alpha is the mask (1 = node, 0 = background, soft falloff at edges)
      - RGB is recovered from the shot whose key color is furthest from the
        pixel's actual value, per pixel — minimizes residual color contamination
    """
    a_rgb = shot_a[..., :3]
    b_rgb = shot_b[..., :3]

    # Per-pixel max-channel difference between shots
    diff = np.max(np.abs(a_rgb - b_rgb), axis=-1)

    # Soft mask: 0 where the two shots match (node), 1 where they differ (bg).
    # Use a small ramp around the threshold for AA edges.
    ramp = max(threshold * 0.5, 1.0 / 255.0)
    bg_mask = np.clip((diff - threshold + ramp) / (2.0 * ramp), 0.0, 1.0)
    alpha = 1.0 - bg_mask

    # Recover color: pick the shot whose key is *farther* from the observed
    # pixel value, per pixel. That shot's pixel has less spill from the key.
    # Because we don't know the key color here at the array level, we pass
    # them as constants below — but a clean heuristic: for each pixel pick
    # whichever shot has the smaller distance to its own pixel's *neighbour*
    # shot value. Simpler and equally good: average the two shots; in pure
    # background regions they cancel toward gray, but those pixels are
    # masked out by alpha=0 anyway. In node regions they are nearly equal.
    rgb = (a_rgb + b_rgb) * 0.5

    out = np.concatenate([rgb, alpha[..., None]], axis=-1)
    return out


# ---------------------------------------------------------------------------
# Clipboard
# ---------------------------------------------------------------------------

def _copy_image_to_clipboard(filepath: str) -> bool:
    """Copy a PNG file's bytes to the system clipboard. Returns True on success."""
    if sys.platform == "darwin":
        script = (
            f'set the clipboard to '
            f'(read (POSIX file "{filepath}") as «class PNGf»)'
        )
        try:
            subprocess.run(
                ["osascript", "-e", script],
                check=True,
                capture_output=True,
                timeout=5,
            )
            return True
        except Exception as exc:
            log.warning("Clipboard copy failed: %s", exc)
            return False
    # Other platforms: not implemented
    return False


# ---------------------------------------------------------------------------
# UI chrome hide/show
# ---------------------------------------------------------------------------

def _hide_node_chrome(node_area):
    """Collapse N-panel and header in the node editor. Returns previous state."""
    space = node_area.spaces.active
    state = {
        "show_region_ui": getattr(space, "show_region_ui", None),
        "show_region_header": getattr(space, "show_region_header", None),
        "show_region_toolbar": getattr(space, "show_region_toolbar", None),
    }
    if state["show_region_ui"]:
        space.show_region_ui = False
    if state["show_region_header"]:
        space.show_region_header = False
    if state["show_region_toolbar"]:
        space.show_region_toolbar = False
    return state


def _restore_node_chrome(node_area, state: dict):
    space = node_area.spaces.active
    for k, v in state.items():
        if v is not None and getattr(space, k) != v:
            try:
                setattr(space, k, v)
            except Exception:
                pass


def _force_redraw(window, area):
    # Tag every area in the window — the full-window screenshot path
    # only flushes if the whole window has been redrawn since the last swap.
    for a in window.screen.areas:
        a.tag_redraw()
    with bpy.context.temp_override(window=window, area=area):
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=3)


# ---------------------------------------------------------------------------
# Core capture flow (shared by visible + region)
# ---------------------------------------------------------------------------

def _capture_pixels(context, node_area, crop_xywh, scratch):
    """Key the dragged editor's crop in window pixels, with a top-left origin."""
    raw_a = os.path.join(scratch, "a.png")
    raw_b = os.path.join(scratch, "b.png")
    window = context.window

    theme_backup = _backup_theme(context)
    chrome_backup = _hide_node_chrome(node_area)
    try:
        _apply_key_theme(context, KEY_A_RGB)
        _force_redraw(window, node_area)
        _full_window_screenshot(raw_a)

        _apply_key_theme(context, KEY_B_RGB)
        _force_redraw(window, node_area)
        _full_window_screenshot(raw_b)
    finally:
        _restore_theme(context, theme_backup)
        _restore_node_chrome(node_area, chrome_backup)
        _force_redraw(window, node_area)

    for p in (raw_a, raw_b):
        if not os.path.exists(p):
            raise RuntimeError(f"Screenshot did not write file: {p}")

    shot_a = _read_png_to_array(raw_a)  # H,W,4 float 0..1, top-down rows
    shot_b = _read_png_to_array(raw_b)
    if shot_a.shape != shot_b.shape:
        raise RuntimeError(
            f"Shot dimensions differ: {shot_a.shape} vs {shot_b.shape}"
        )
    img_h, img_w = shot_a.shape[:2]

    # Account for HiDPI: screenshot may be 2x the window pixel dims
    win_w = window.width
    scale = img_w / win_w if win_w else 1.0
    cx, cy, cw, ch = crop_xywh
    sx = int(round(cx * scale))
    sy = int(round(cy * scale))
    sw = int(round(cw * scale))
    sh = int(round(ch * scale))

    # Clamp to image bounds
    sx = max(0, min(sx, img_w))
    sy = max(0, min(sy, img_h))
    sw = max(1, min(sw, img_w - sx))
    sh = max(1, min(sh, img_h - sy))

    crop_a = shot_a[sy:sy + sh, sx:sx + sw, :]
    crop_b = shot_b[sy:sy + sh, sx:sx + sw, :]
    return _difference_matte(crop_a, crop_b)


def _composite_node_passes(black, white):
    """Recover straight RGBA from two RGB draws in the editor's blend space."""
    # On black we get foreground * alpha. White adds exactly 1 - alpha.
    # Unlike a threshold, this keeps antialiasing, shadows and translucent links.
    rgb = black.astype(np.float32)
    alpha = 1.0 - (white.astype(np.float32) - rgb).mean(axis=2, keepdims=True) / 255.0
    np.clip(alpha, 0.0, 1.0, out=alpha)
    rgb /= np.maximum(255.0 * alpha, 1.0)
    np.clip(rgb, 0.0, 1.0, out=rgb)
    return np.concatenate((rgb, alpha), axis=2)


def _render_node_thumbnail(context, area, rect):
    """Render only the chosen Node Editor, before sidebars and window overlays."""
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, top, width, height = rect
    left = x - region.x
    bottom = context.window.height - top - height - region.y
    passes = []
    errors = []

    def clear_canvas():
        if bpy.context.area != area or len(passes) >= 2:
            return
        try:
            value = float(len(passes))
            gpu.state.active_framebuffer_get().clear(color=(value, value, value, 1.0))
        except Exception as exc:
            errors.append(exc)

    def read_canvas():
        if bpy.context.area != area or len(passes) >= 2:
            return
        try:
            x0, y0, w, h = gpu.state.viewport_get()
            sx, sy = w / region.width, h / region.height
            px, py = x0 + round(left * sx), y0 + round(bottom * sy)
            pw, ph = round(width * sx), round(height * sy)
            fb = gpu.state.active_framebuffer_get()
            buf = fb.read_color(px, py, pw, ph, 4, 0, 'UBYTE')
            pixels = np.frombuffer(buf, dtype=np.uint8).reshape(ph, pw, 4)
            passes.append(pixels[::-1, :, :3].copy())
        except Exception as exc:
            errors.append(exc)

    theme = context.preferences.themes[0].node_editor
    space = area.spaces.active
    overlay = space.overlay
    backdrop = space.tree_type == 'CompositorNodeTree' and space.show_backdrop
    grid, path = theme.grid_levels, overlay.show_context_path
    handlers = []
    try:
        theme.grid_levels = 0
        overlay.show_context_path = False
        if backdrop:
            space.show_backdrop = False
        for fn, stage in ((clear_canvas, 'PRE_VIEW'), (read_canvas, 'POST_VIEW')):
            handlers.append(bpy.types.SpaceNodeEditor.draw_handler_add(fn, (), 'WINDOW', stage))
        # Draw without swapping the user's window to the black or white pass.
        for _ in range(2):
            area.tag_redraw()
            bpy.ops.wm.redraw_timer(type='DRAW_WIN', iterations=1)
    finally:
        for handler in handlers:
            bpy.types.SpaceNodeEditor.draw_handler_remove(handler, 'WINDOW')
        theme.grid_levels = grid
        overlay.show_context_path = path
        if backdrop:
            space.show_backdrop = True
        area.tag_redraw()
    if errors:
        raise errors[0]
    if len(passes) != 2:
        raise RuntimeError("Node Editor did not draw both thumbnail passes")
    return _composite_node_passes(*passes)


def node_render_settings(context):
    """Return the inset fraction and PNG side length for all square node captures."""
    addon = context.preferences.addons.get(__package__)
    if addon:
        prefs = addon.preferences
        return prefs.node_render_margin / 100.0, prefs.node_render_resolution
    return DEFAULT_MARGIN_PERCENT / 100.0, DEFAULT_RESOLUTION


def _sample_axis(pixels, center, span, size):
    """Resample the first axis, treating pixels outside the canvas as transparent."""
    step = span / size
    # Integrate the full pixel footprint when reducing to keep thin wires.
    # A one-pixel footprint gives linear interpolation when enlarging.
    width = max(step, 1.0)
    result = np.zeros((size, *pixels.shape[1:]), dtype=np.float32)
    for i in range(size):
        mid = center + (i + 0.5 - size / 2) * step
        lo, hi = mid - width / 2, mid + width / 2
        start = max(0, math.floor(lo))
        end = min(len(pixels), math.ceil(hi))
        if start >= end:
            continue
        indices = np.arange(start, end)
        coverage = np.minimum(indices + 1, hi) - np.maximum(indices, lo)
        weights = (coverage / width).astype(np.float32)
        np.einsum('i,ijk->jk', weights, pixels[start:end], out=result[i])
    return result


def _render_square(pixels, size, *, center=None, side=None):
    """Sample a square directly into the output without allocating padded borders."""
    h, w = pixels.shape[:2]
    if center is None:
        if h == w == size:
            return pixels
        center = (w / 2, h / 2)
        side = max(h, w)
    # Filter premultiplied color to keep transparent edges free of dark halos.
    source = pixels.copy()
    source[:, :, :3] *= source[:, :, 3:]
    rows = _sample_axis(source, center[1], side, size)
    square = _sample_axis(rows.swapaxes(0, 1), center[0], side, size).swapaxes(0, 1)
    rgb, alpha = square[:, :, :3], square[:, :, 3:]
    np.divide(rgb, alpha, out=rgb, where=alpha > 0)
    return square


def save_thumbnail(context, asset, pixels):
    final_path, asset_path = capture_thumbnail.thumbnail_paths(asset)
    os.makedirs(os.path.dirname(final_path), exist_ok=True)
    _write_array_to_png(pixels, final_path, display_rgb=True)
    if not asset.asset_data:
        asset_path = final_path
    msg = capture_thumbnail.apply_thumbnail(context, asset, final_path, asset_path)
    if context.scene.no3d_thumbnail_clipboard and not _copy_image_to_clipboard(final_path):
        msg += " — clipboard copy unavailable"
    return msg


def _capture_and_process(context, node_area, crop_xywh, *, asset=None, thumbnail=False):
    if asset is not None or thumbnail:
        # The drawn square is the final composition. The margin is a guide only.
        _, resolution = node_render_settings(context)
        pixels = _render_node_thumbnail(context, node_area, crop_xywh)
        pixels = _render_square(pixels, resolution)
        if asset is not None:
            return save_thumbnail(context, asset, pixels)
        tree = node_area.spaces.active.edit_tree
        return save_screenshot(context, tree.name if tree else "node_tree", pixels, display_rgb=True)

    tree = node_area.spaces.active.node_tree
    with tempfile.TemporaryDirectory(prefix="no3d-node-") as scratch:
        pixels = _capture_pixels(context, node_area, crop_xywh, scratch)
    return save_screenshot(context, tree.name if tree else "node_tree", pixels)


def save_screenshot(context, name, pixels, *, display_rgb=False):
    """Write a standalone PNG without assigning or exporting an asset preview."""
    final_path = os.path.join(_resolve_output_dir(context), _build_filename(name))
    os.makedirs(os.path.dirname(final_path), exist_ok=True)
    if os.path.exists(final_path):
        stem, ext = os.path.splitext(final_path)
        final_path = f"{stem}_{datetime.datetime.now():%f}{ext}"
    _write_array_to_png(pixels, final_path, display_rgb=display_rgb)

    clip_ok = _copy_image_to_clipboard(final_path)
    if clip_ok:
        msg = f"Node screenshot saved to {final_path} — image copied to clipboard"
    else:
        msg = f"Node screenshot saved to {final_path} — clipboard copy unavailable"
    print(f"[no3d_asset_developer] {msg}")
    return msg


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class NO3D_OT_node_screenshot_visible(Operator):
    """Capture the visible node editor area as a transparent PNG."""
    bl_idname = "no3d.node_screenshot_visible"
    bl_label = "Capture Visible Area"
    bl_description = (
        "Screenshot the entire visible node editor canvas as a "
        "transparent PNG and copy it to the clipboard"
    )
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'NODE_EDITOR'

    def execute(self, context):
        node_area = context.area

        # Window pixel rect of the area, top-left origin
        # Blender area.y is bottom-up; convert.
        win_h = context.window.height
        x = node_area.x
        y_top = win_h - (node_area.y + node_area.height)
        w = node_area.width
        h = node_area.height

        try:
            msg = _capture_and_process(context, node_area, (x, y_top, w, h))
        except Exception as exc:
            log.exception("Node screenshot failed")
            self.report({'ERROR'}, f"Screenshot failed: {exc}")
            return {'CANCELLED'}

        self.report({'INFO'}, msg)
        return {'FINISHED'}


class _RegionCaptureBase(Operator):
    """Shared modal drag-rect machinery for region + thumbnail captures."""
    bl_options = {'REGISTER'}

    # Subclasses override these
    SQUARE_LOCK = False
    SHOW_GUIDES = False
    HINT = "Drag to select capture region — ESC to cancel"

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'NODE_EDITOR'

    def _capture_target(self, context):
        return None

    def invoke(self, context, event):
        self._asset = self._capture_target(context)
        self._area = context.area
        hint = self.HINT
        if context.area.ui_type == 'ASSETS':
            # Pin this browser's selection before the cursor moves into a graph.
            self._asset = getattr(getattr(context, 'asset', None), 'local_id', None)
            if self._asset is None or not self._asset.asset_data or self._asset.library:
                self.report({'ERROR'}, "Select a local, editable asset for its thumbnail")
                return {'CANCELLED'}
            if not any(a.type == 'NODE_EDITOR' for a in context.screen.areas):
                self.report({'WARNING'}, "Open a Node Editor in this window to draw the thumbnail")
                return {'CANCELLED'}
            self._area = None
            hint = f"Drag a square in a Node Editor for {self._asset.name} — ESC to cancel"
        self._dragging = False
        self._start = None      # (rx, ry) in REGION px (bottom-up)
        self._end = None
        self._draw_handler = None
        self._panning = False    # spacebar held — translate marquee
        self._pan_anchor = None  # mouse pos when panning began
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        self.report({'INFO'}, hint)
        return {'RUNNING_MODAL'}

    def _begin_drag(self, context, event):
        for area in context.screen.areas:
            if area.type != 'NODE_EDITOR' or (self._area and area != self._area):
                continue
            region = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if region is None or not (
                region.x <= event.mouse_x < region.x + region.width and
                region.y <= event.mouse_y < region.y + region.height
            ):
                continue
            self._area, self._region = area, region
            self._start = self._end = self._mouse_in_region(event)
            self._dragging = True
            self._draw_handler = bpy.types.SpaceNodeEditor.draw_handler_add(
                self._draw_marquee, (context,), 'WINDOW', 'POST_PIXEL',
            )
            return

    def cancel(self, context):
        self._cleanup(context)

    def _cleanup(self, context):
        if self._draw_handler is not None:
            try:
                bpy.types.SpaceNodeEditor.draw_handler_remove(
                    self._draw_handler, 'WINDOW',
                )
            except Exception:
                pass
            self._draw_handler = None
        if self._area:
            self._area.tag_redraw()
        try:
            context.window.cursor_modal_restore()
        except Exception:
            pass

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            self._cleanup(context)
            self.report({'INFO'}, "Capture cancelled")
            return {'CANCELLED'}

        # Spacebar: hold to translate the current marquee instead of resizing
        if event.type == 'SPACE':
            if event.value == 'PRESS' and self._dragging:
                self._panning = True
                self._pan_anchor = self._mouse_in_region(event)
                context.window.cursor_modal_set('SCROLL_XY')
                return {'RUNNING_MODAL'}
            if event.value == 'RELEASE':
                if self._panning:
                    self._panning = False
                    self._pan_anchor = None
                    context.window.cursor_modal_set('CROSSHAIR')
                return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            if self._dragging:
                cur = self._mouse_in_region(event)
                if self._panning and self._pan_anchor is not None:
                    dx = cur[0] - self._pan_anchor[0]
                    dy = cur[1] - self._pan_anchor[1]
                    sx, sy = self._start
                    ex, ey = self._end
                    self._start = (sx + dx, sy + dy)
                    self._end = (ex + dx, ey + dy)
                    self._pan_anchor = cur
                else:
                    self._end = cur
                self._area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE':
            if event.value == 'PRESS' and not self._dragging:
                self._begin_drag(context, event)
                return {'RUNNING_MODAL'}
            if event.value == 'RELEASE' and self._dragging:
                self._end = self._mouse_in_region(event)
                self._dragging = False
                rect = self._region_rect_window_px(context)
                self._cleanup(context)
                if rect is None or rect[2] < 4 or rect[3] < 4:
                    self.report({'INFO'}, "Region too small — cancelled")
                    return {'CANCELLED'}

                try:
                    # Writing a PNG refreshes the Asset Browser's file list. Stay
                    # in the chosen editor until the pinned ID has its preview.
                    with context.temp_override(area=self._area, region=self._region):
                        msg = _capture_and_process(context, self._area, rect,
                                                   asset=self._asset, thumbnail=self.SQUARE_LOCK)
                except Exception as exc:
                    log.exception("Region capture failed")
                    self.report({'ERROR'}, f"Capture failed: {exc}")
                    return {'CANCELLED'}
                self.report({'INFO'}, msg)
                return {'FINISHED'}

        return {'RUNNING_MODAL'}

    def _mouse_in_region(self, event):
        return (
            event.mouse_x - self._region.x,
            event.mouse_y - self._region.y,
        )

    def _square_corners_region(self):
        """Return (x0, y0, x1, y1) in REGION coords with square lock applied
        if SQUARE_LOCK. Anchor is _start, opposite corner follows cursor but
        with W = H = max(|dx|, |dy|), preserving the cursor's quadrant.
        """
        if self._start is None or self._end is None:
            return None
        ax, ay = self._start
        bx, by = self._end
        if not self.SQUARE_LOCK:
            return ax, ay, bx, by
        dx = bx - ax
        dy = by - ay
        side = max(abs(dx), abs(dy))
        sx = 1 if dx >= 0 else -1
        sy = 1 if dy >= 0 else -1
        if self.SQUARE_LOCK:
            # Keep the preview and readback inside this canvas, even when panning.
            w, h = self._region.width, self._region.height
            side = min(side, w, h)
            ax = min(max(ax, 0), w - side) if sx > 0 else min(max(ax, side), w)
            ay = min(max(ay, 0), h - side) if sy > 0 else min(max(ay, side), h)
        return ax, ay, ax + sx * side, ay + sy * side

    def _region_rect_window_px(self, context):
        """Final crop rect in WINDOW px (top-left origin)."""
        corners = self._square_corners_region()
        if corners is None:
            return None
        x0, y0, x1, y1 = corners
        rx = min(x0, x1)
        ry = min(y0, y1)
        rw = abs(x1 - x0)
        rh = abs(y1 - y0)
        if rw < 1 or rh < 1:
            return None
        win_x = self._region.x + rx
        region_top_in_window_topdown = (
            context.window.height - (self._region.y + self._region.height)
        )
        win_y_topdown = region_top_in_window_topdown + (
            self._region.height - (ry + rh)
        )
        return (int(win_x), int(win_y_topdown), int(rw), int(rh))

    def _draw_marquee(self, context):
        if not self._dragging or bpy.context.area != self._area:
            return
        corners = self._square_corners_region()
        if corners is None:
            return
        x0, y0, x1, y1 = corners
        # normalize for fills
        lo_x, hi_x = sorted((x0, x1))
        lo_y, hi_y = sorted((y0, y1))

        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA')

        # subtle fill of marquee
        fill = [(lo_x, lo_y), (hi_x, lo_y), (hi_x, hi_y), (lo_x, hi_y)]
        fill_batch = batch_for_shader(shader, 'TRI_FAN', {"pos": fill})
        shader.bind()
        shader.uniform_float("color", (1.0, 0.4, 0.0, 0.08))
        fill_batch.draw(shader)

        # outer outline
        gpu.state.line_width_set(2.0)
        outline = [
            (lo_x, lo_y), (hi_x, lo_y), (hi_x, hi_y), (lo_x, hi_y), (lo_x, lo_y),
        ]
        outline_batch = batch_for_shader(shader, 'LINE_STRIP', {"pos": outline})
        shader.uniform_float("color", (1.0, 0.4, 0.0, 1.0))
        outline_batch.draw(shader)

        if self.SHOW_GUIDES:
            margin, _ = node_render_settings(context)
            side = hi_x - lo_x  # square: w == h
            inset = side * margin
            ix0 = lo_x + inset
            iy0 = lo_y + inset
            ix1 = hi_x - inset
            iy1 = hi_y - inset

            # margin guide (dashed-look via thinner solid line for now)
            gpu.state.line_width_set(1.0)
            inner = [
                (ix0, iy0), (ix1, iy0), (ix1, iy1), (ix0, iy1), (ix0, iy0),
            ]
            inner_batch = batch_for_shader(shader, 'LINE_STRIP', {"pos": inner})
            shader.uniform_float("color", (1.0, 0.85, 0.2, 0.7))
            inner_batch.draw(shader)

            # center indicator: X from corner to corner (crossing point = exact center)
            cross = [
                (lo_x, lo_y), (hi_x, hi_y),
                (lo_x, hi_y), (hi_x, lo_y),
            ]
            cross_batch = batch_for_shader(shader, 'LINES', {"pos": cross})
            shader.uniform_float("color", (1.0, 1.0, 1.0, 0.6))
            cross_batch.draw(shader)

        gpu.state.blend_set('NONE')
        gpu.state.line_width_set(1.0)


class NO3D_OT_node_screenshot_region(_RegionCaptureBase):
    """Drag a rectangle in the node editor; capture that region as transparent PNG."""
    bl_idname = "no3d.node_screenshot_region"
    bl_label = "Capture Region"
    bl_description = (
        "Drag a rectangle to define the capture region. ESC cancels"
    )

    SQUARE_LOCK = False
    SHOW_GUIDES = False
    HINT = "Drag to select capture region — ESC to cancel"


class NO3D_OT_node_screenshot_thumbnail(_RegionCaptureBase):
    """Square-locked thumbnail capture with center + margin guides."""
    bl_idname = "no3d.node_screenshot_thumbnail"
    bl_label = "Capture Thumbnail"
    bl_description = (
        "Drag a square region with center and margin guides. "
        "From the Asset Browser, replace the selected preview with the transparent capture. ESC cancels"
    )

    @classmethod
    def poll(cls, context):
        area = context.area
        return area is not None and (area.type == 'NODE_EDITOR' or area.ui_type == 'ASSETS')

    SQUARE_LOCK = True
    SHOW_GUIDES = True
    HINT = "Drag a square — center & margin guides shown — ESC to cancel"


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

_classes = (
    NO3D_OT_node_screenshot_visible,
    NO3D_OT_node_screenshot_region,
    NO3D_OT_node_screenshot_thumbnail,
)


# Keymap: shortcuts only fire while the Node Editor is the active area.
# Ctrl+Shift+Alt + V / R / T — verified free in default + your current keymap.
_KEYMAP_BINDINGS = (
    ("no3d.node_screenshot_visible",   "V"),
    ("no3d.node_screenshot_region",    "R"),
    ("no3d.node_screenshot_thumbnail", "T"),
)

_addon_keymaps = []


def _register_keymaps():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if kc is None:
        return  # background mode; no addon keyconfig available
    km = kc.keymaps.new(name="Node Editor", space_type="NODE_EDITOR")
    for op_idname, key in _KEYMAP_BINDINGS:
        kmi = km.keymap_items.new(
            op_idname,
            type=key,
            value="PRESS",
            ctrl=True,
            shift=True,
            alt=True,
        )
        _addon_keymaps.append((km, kmi))


def _unregister_keymaps():
    for km, kmi in _addon_keymaps:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _addon_keymaps.clear()


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    _register_keymaps()


def unregister():
    _unregister_keymaps()
    for cls in reversed(_classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
