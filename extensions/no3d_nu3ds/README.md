# No3d Nu3ds Hud Overlays — development preview

In Blender's 3D View sidebar, open **Nu3ds**. Toggle visibility or recall Print,
Measure, or Print + Measure. **Authoring Workspace** duplicates the current
workspace and opens a live viewport with native element, style and bookmark
controls. The prior workspace is retained.

Bookmark the current working configuration; use Update to replace a bookmark
explicitly. Rename/reorder preserve stable IDs. Right-click a Recall button to
assign its own shortcut. No default keys are installed. Peek Dimensions can be
bound to a held key; a button invocation gives a brief readout. Hide All cancels
persistent and temporary Nu3ds without deleting states.

Units derive from scene scale. Unitless scenes display BU and suppress the
physical print envelope. Object Mode only in this first preview. Existing NO3D
Tools Show Build Plate remains authoritative while active, preventing double
bed drawing; turn it off to calibrate Nu3ds' independent bed settings.

Configurations live outside the extension install folder, under Blender config
`no3d_nu3ds_dev/bookmarks.json`; `NO3D_NU3DS_LIBRARY` selects an isolated library
for development/tests. Export/import JSON configurations, not scene geometry or
font files. Missing fonts fall back to Blender's font.

Native modal operators can consume shortcut events; universal dismissal during
all third-party tools is not claimed. Attribute, wire-peek, relationship,
keyspy, editable transform popups and Edit Mode measurements remain deferred.
This is unrelated to the separate HUD project. No customer UI promotion or
public release is implied by this prototype.


Development launch: run `tools/launch_nu3ds_preview.command` from the source
checkout to open a separate factory Blender with two calibration objects,
Nu3ds registered from source and a project-local bookmark library. It does not
save Blender preferences. This launcher intentionally creates a fresh test
scene; open your saved calibration scene afterward if desired. The packaged
ZIP is available for explicit local extension installation.

Validation: Blender 5.2 registration/build, evaluated modifier dimensions,
signed scales, world selection bounds, unit conversion, bookmark persistence,
JSON round-trip, failed-write rollback and font cleanup pass automated tests.
The live preview renders all three elements without recorded draw errors.
Native Assign/Change/Remove shortcut acceptance and held-key interaction with
modeling tools remain unverified; these are release gates, not inferred from
registration. The legacy print-bed preference has not been migrated into
Nu3ds; compatibility currently means leaving the existing operator untouched
and suppressing the Nu3ds bed while that legacy overlay is enabled.


## 0.2 visual calibration

The dimension outline uses a constant pixel clearance around the projected
outer bounding-box silhouette. Interior corners are suppressed. Only edges
with visible dimension labels receive a span. Edge selection has hysteresis,
and rotated text is kept within a readable half-turn. The build-plate label
uses the same upright rule. This changes the Nu3ds renderer; the independent
legacy NO3D Tools build-plate implementation is not replaced.

Shared bed/dimension hairlines default to green, without label backgrounds.
Axis text can follow the live Blender theme or explicit colors. Tooltip and
edge labels format the same measurement snapshot. Short, clipped and
foreshortened labels are suppressed; the tooltip retains all XYZ values.

Style Calibration begins with Typography. With Font file blank, the bundled
Doto variable font starts at Weight 400 and Roundness 100, tracking 1.2 (120%
of normal glyph advance). Selecting a variable font exposes every fvar axis,
including custom axes, using its name, minimum, maximum and default. Values
are range-clamped and individually resettable; static fonts report no axes.
Changing the font resets its variations; recalling a bookmark restores the
font and its saved values together. Size and tracking are separate controls.

A declared, bundled pure-Python fontTools wheel prepares static font instances
in the bookmark library's sibling font-cache folder, outside draw callbacks.
Changes are debounced; the previous/default display may briefly persist while
a font is prepared. Cached instances avoid regenerating unchanged choices.
Missing or unsupported files report an error and use Blender's fallback.
Exported bookmarks carry variation values, not custom font binaries.

### 0.2.1 — fixed scene-origin plate

Overlay Set → Print Bed Preview → **Plate at Scene Origin** switches between
following the measured target and centering the plate at world X/Y zero, with
its print surface at Z=0. The fixed plate remains visible with no measurable
target in Object Mode. Red means the current measured bounds extend outside
the fixed volume, including below Z=0; follow mode retains size-only fit.
The toggle is stored in bookmarks and uses
`view3d.nu3ds_toggle_bed_origin` for shortcut assignment. Existing bookmarks
without this setting keep selection-following behavior. Native shortcut
assignment remains pending operator acceptance. The separate legacy NO3D
Tools Show Build Plate renderer is unchanged and still owns the bed while
its preference is enabled.

### 0.2.2 — FRONT marker and printer name

The print plate now marks its physical front (-Y) with an inward-positioned
**FRONT** label and an arrow pointing toward that edge. The marker uses twice
the envelope label's resolved font size, the same font axes and fit color,
and stays upright while orbiting. Clipped or foreshortened views suppress it
instead of moving the front to another edge.

The envelope caption uses the printer selected in NO3D Tools Print Output
when available, with its existing configured envelope dimensions. The
fallback label remains available when no printer is specified or NO3D Tools
is unavailable. Printer names are read through Blender's dynamic enum UI
contract; no printer catalog is duplicated or cross-extension Python imported.

### 0.2.3 — FRONT fixed to the bed plane

FRONT and its arrow now occupy fixed coordinates on the plate's bottom plane.
They rotate, foreshorten and scale with the bed as the viewport moves; there
is no camera-facing rotation or screen-size compensation. The chosen font,
variable axes and tracking are rasterized into a cached transparent overlay,
without adding scene objects. Nominal size still uses twice the envelope
font-size setting, converted to physical size (0.5 mm per nominal size unit).
The printer/envelope caption keeps its existing screen-space behavior.

### 0.3.0 — Dimensions During Edits

Overlay Set → **Dimensions During Edits** hides dimension readouts until an
editing operation. Object Mode shows full XYZ boundary context, including
unchanged values. Mesh Edit Mode shows selected edge lengths and adds edges
connected to selected vertices during transforms, with Nu3ds typography and
colors. Labels remain horizontal and are anchored to the visible portion of
their edge. Edge lengths can use physical world space or unscaled mesh space.

The edit tooltip independently offers **Changed axes** or **All XYZ**. It
measures the whole editable base mesh in Edit Mode and evaluated geometry in
Object Mode. It does not substitute the selected face's width/height for the
whole mesh. Native modals stay visible during pauses. Confirm briefly retains
the result; cancel back to the baseline clears it. Numeric size changes without
a modal use the configurable result-hold interval. Playback and frame/target
changes reset tracking.

Native edge lengths are temporarily suppressed to avoid duplicate labels and
restored when this mode ends. A manual native-overlay change takes over for
that activation. No native selection flags, coordinates or keymaps are changed.
Manual Peek bypasses quiet mode; Hide All clears temporary tracking.

Verified with Blender's native event-simulation test facility in a disposable
GUI process: X/Y scale, pause, confirmation, cancellation, face translation,
unchanged selected edges, dynamic connected edges and cursor readout. Custom
third-party modal tools and native shortcut assignment remain operator review
items. Mesh Edit Mode uses raw editable geometry; evaluated modifier-cage
labels, curve editing and sculpt behavior are not covered by this pass.

### 0.3.1 — Calibrated defaults

New and reset configurations use the approved screenshot calibration: bundled
Doto roundness 100 and weight 900, 18 px text, 1.14 character spacing, 4.03 px
lines, 22.19 px corner ticks, green text/wires, axis letters and theme accents.
Scale and target headings are hidden. Other spacing and element overrides
retain the displayed defaults. Existing saved bookmarks remain independent.

### 0.3.2 — Independent Peek and Temporary Hide

Temporary Hide now has its own `view3d.nu3ds_temporary_hide` operator and
shortcut identity. Existing `wm.nu3ds_peek` bindings remain valid, including
legacy bindings with `hide=True`. UI actions set their intended properties
explicitly; remembered action properties cannot turn Peek into Hide.

Both keys can be held together. Hide suppresses the viewport's persistent and
temporary Nu3ds without changing its Visible setting. Releasing Hide reveals
Peek only if Peek is still held; releasing Peek while hidden leaves Hide
active. Hide All clears both, and subsequent releases cannot re-show them.

### 0.4.0 — Command Feedback

Overlay Set → **Command Feedback** adds an optional, bookmarkable readout in a
configurable viewport corner. It uses shared Nu3ds typography/color, with an
optional text-size override, command identifier and result-hold duration.
For example, `G · Move` remains visible while the native transform is active.
Commands do not require selection or geometry. Temporary Hide, Hide All and
native overlay visibility also apply to command feedback.

The passive observer never invokes a guessed command or alters keymaps.
**Active** is observed through Blender's modal-operator list; **Executed** is
observed through retained operator history. **Ended** does not assert whether a
modal was confirmed or cancelled. The optional shortcut lookup separately
reports **Binding found**, **Unavailable here**, multiple candidates, or
**No match in checked keymaps**. It checks standard mode, 3D View and global
user keymaps with operator polling, not Blender's full tool/gizmo/modal dispatch
chain. A binding match does not prove execution; a missing observed command
does not prove that the key is unassigned. Instant commands absent from retained
history remain lookup-only. Commands consumed in UI popups, invoked through
Python, delayed beyond input correlation or intercepted by other modal tools
may not be reported. Ordinary text entry outside the viewport is ignored.

No key bindings are installed. `view3d.nu3ds_toggle_commands` is the assignable
toggle. Native G/X handling, retained/unretained instant commands, context/poll
checks, no-selection rendering, hide/peek coexistence, lifetime and persistence
have automated coverage; user review and the full shortcut-menu cycle remain
separate acceptance steps.

### 0.4.1 — Missing-operator shortcut recovery

Shortcuts can outlive their registered operators. Command Feedback now handles
Blender's missing-RNA KeyError and failing third-party poll callbacks as
unavailable candidates. A final observer error boundary records unexpected
diagnostic failures without interrupting the original input event. Existing
shortcuts are retained; the missing operator's add-on is not altered.

### 0.5.0 — Attribute authoring v0

Mesh Edit Mode now offers Boolean point/edge/face masks from selection with
pt.001 / edg.001 / face.001 names, assignment, search, rename and matching
selection. Each published mask gets a stable output in a reusable mesh-owned
Object Attributes group. Explicit Add Collection inserts its portal into the
matching visible node editor. Shared mesh users share that group. Selected
labels use HUD typography; editing uses native popups, not clickable labels.
Numeric attributes, vertex groups and face corners remain deferred. External
hand-authored Named Attribute references are not automatically renamed.

### 0.5.1 — HUD navigation and measurement sources

The panel title is **NO3D Hud Overlays** and the sidebar tab is **HUD**.
No3d Dev Power Panel slot 7 is now **HUD**, opening that tab and the sidebar.
The old Toggle Sidebar operator remains available for existing bindings.
Internal extension ID and Nu3ds project folder remain unchanged; this Blender
HUD is still separate from the physical hud-launcher project.

Overlay Set → Measure is bookmarkable:
- Final Output (default): direct mesh, curve control hulls, point positions and
  recursively transformed Geometry Nodes instances.
- Mesh Only: direct evaluated mesh component, excluding unrealized instances.
  Empty output displays “No mesh output”.
- Original Geometry: source geometry before modifiers.

Boundary and tooltip use the same snapshot. Mesh Edit Mode continues to measure
editable base geometry. Curve control-hull bounds are conservative for Bezier
curves and may exceed the visible curve; curve radius/rendered thickness is not
included. Volumes and Grease Pencil are not covered. Exact evaluated spline
bounds and large-instance performance calibration remain follow-up work.

### 0.6.0 — Full Preferences editor and configurable sidebar

Open **HUD → Open HUD Preferences**, or Preferences → Add-ons →
**NO3D Hud Overlays**. The selected **Editing viewport** is an explicit target:
Preferences edits that viewport's existing working configuration, not a separate
copy. Closing it leaves an unavailable target until you choose another.

Every settings section has **Show in HUD sidebar**. **N-panel Contents** collects
all section switches. These are global add-on preferences, independent of HUD
bookmarks. Default sidebar sections are Measurements, Interaction and Attribute
Authoring. Appearance, Print Plate, Overlay Elements, HUD States and Diagnostics
remain fully editable in Preferences. Show/Hide All, States, Peek and Open
Preferences are always accessible in the sidebar.

Working changes update the viewport live; use HUD States → Bookmark Current or
Update to save a reusable configuration. Blender's Save Preferences persists
sidebar organization. Bookmarks remain in the existing local library and can be
exported/imported between machines; the extension feed distributes code and
bundled fonts, not personal bookmarks, themes or custom font files.

Install/update from the No3d Dev feed:
https://node-dojo.github.io/no3d-dev/index.json
HUD requires Blender 5.2+. No3d Dev 4.6.4 adds the slot-7 HUD shortcut. Install HUD
once on each machine; subsequent releases appear as normal extension updates.

## Temporary value overlay · 0.6.6

In Modeling 1.0.16, open the native Edit Mode pie with Command+Shift+A for a brief preview. Mask members show in NO3D yellow. Float values use ink through gray to yellow on a 0–1 scale, expanding to the visible range for values outside those limits. Inspect reads a value at the pointer. Click or press Esc to stop. Pin follows the active compatible attribute until unpinned, changing object or domain, leaving Edit Mode or closing the viewport.

The preview reads visible elements of the active edit mesh, including unselected ones. It respects viewport overlays and X-ray. It creates no scene data or saved HUD state. The overlay uses the existing draw handlers and caches GPU data until the target or geometry changes. No Weight Paint session is started.
