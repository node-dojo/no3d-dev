# No3d Modeling V1

Feature Tools and Attribute Authoring now share the Modeling sidebar. Power Panel slot 8 opens Modeling. The legacy package ID `no3d_cad_wip` and operator IDs remain for compatibility. Attribute authoring operators retain their prior IDs but are owned here; HUD keeps rendering/style only.

In Edit Mode use New Attribute from Selection, Find Attribute, assignment, selection and collection insertion. Existing Feature Tool actions remain available in viewport and node editor. Cursor-palette redesign is the next iteration, not part of this consolidation.

## Preserved Feature Tools documentation

# No3d CAD.wip

Live development container for No3d CAD experiments.

The extension provides a source-reloadable panel under
`3D View > Sidebar > NO3D Dev` and the Geometry Node Editor sidebar. Its
Feature Tools are **New F-Tool** and **Add Split with Plane**.

The viewport also provides a mesh-line shortcut family:

- **Shift-4** creates an edge from the 3D cursor and immediately begins moving
  its second point.
- **Shift-Command-4** performs the same gesture as an F-Tool. If no target is
  selected, the status bar asks for one and the next object click supplies it.
  A target with no Geometry Nodes modifier receives a blank native
  Geometry-in/Geometry-out pass-through; the new F-Tool Embed is placed in
  that tree disconnected, ready for the author to wire deliberately.

## Embed existing objects

In the 3D View or Outliner, select one or more feature objects and make their
intended owner the active object. Selection is resolved across the View Layer,
so invoking the shortcut from a Local View does not discard selected objects
outside that viewport. **Embed Selected as F-Tools** parents the feature
objects without changing their world transforms and adds their evaluated
  geometry as an unconnected node in the owner's active Geometry Nodes tree.

- One feature object creates one direct **F-Tool Embed** node in the owner tree.
- Two or more feature objects create one tangible, owner-specific
  `<Owner> · F-Tool Set` node group. It exposes one Object socket per feature,
  passes each through an F-Tool Embed, and combines them with Join Geometry.
- A target without Geometry Nodes receives a native pass-through modifier.
- Repeated selection of an already embedded object is ignored rather than
  duplicated.

The created direct Embed node or F-Tool Set node is placed at the center of the
Node Editor currently displaying the target tree. If that position overlaps an
existing node, placement searches outward for the nearest clear location. When
the target tree is not visible, the same search begins from the graph's center.
The node is never connected to Group Output or another existing node.

New embeds use **F-Tool Embed · Transform**, promoted from the authored
`F-Tool Embed.001` in the cave-shelves workbench. It exposes Geometry and
Transform outputs plus the Original/Relative menu (Relative by default).
The bundled definition has a stable identity; numeric suffixes in other files
are not treated as interchangeable. Existing definitions and uses are untouched.

The operator's **Feature Display** property in Adjust Last Operation defaults
to **Unchanged**: no child modifier is added, and source visibility/display flags
and modifier stacks are preserved. Parenting still preserves world transforms.

**Bounding**, **Wire**, and **Hidden** remain explicit opt-in tools. They use the
`f-tool child` modifier and its matching reconstruction embed, bundled in
`ftool_visibility.blend`. These modes support mesh sources and require an
existing child modifier to be last. They do not change Object/Outliner flags.
Reloading the add-on never migrates existing objects or embed nodes.

Enable **Expose Objects in Modifier** in Adjust Last Operation when duplicates
of the owner should carry independently duplicated feature-object assignments
through Blender's modifier interface. Leave it off when the duplicate should
continue sharing the embedded references.

In the Geometry Node Editor, select one or more nodes with assigned Object
inputs and run **Expose Object Inputs in Modifier** from the NO3D Dev panel.
The command creates Group Input sockets all the way through the current nested
group path and preserves each assigned Object at the modifier level. Existing
Group Input connections are reused and repaired rather than duplicated.

The default 3D View shortcut is **Shift-Command-F** on macOS. It is declared in
`keymaps.py` and registered in Blender's add-on keyconfig, so users can change
or disable it in Preferences > Keymap without changing operator code.

## Governing invariant

No3d CAD may author native Blender data and relationships, but saved `.blend`
files must remain useful in a compatible Blender installation where this
extension is absent.

## Referenced objects

Right-click an Object datablock field that points to an object outside the
current scene and choose **Relink Object to Current Scene**. The operation
restores collection membership for the existing datablock; it preserves object
identity, transforms, parenting, modifiers, and every existing reference.

This is a general Object-field affordance rather than an F-Tool-only command,
so it is available wherever Blender exposes a resolvable Object property.

## Feature Tools

- **New F-Tool** creates a one-point reference mesh with a pass-through
  Geometry Nodes modifier. Its minimal embed group reads the bound reference
  through Object Info and outputs that evaluated geometry. It does not prescribe
  a merge, boolean, or owner-geometry pass-through; those are additive choices
  made by authored embed definitions. Selecting either the owner or reference
  exposes direct node-group datablock selectors for both halves, making them
  independently hot-swappable without changing add-on code.
- **Add Split with Plane** creates a wire plane at the active object's local
  bounds center, inserts `Split with Plane [wip]` before the active Geometry
  Output, binds the plane, and begins placement when invoked from the viewport.

Definitions resolve from the current file, then the extension's local WIP
library, then their existing asset bundle inside the registered `NO3D - WIP`
library.

## Feature Tool search

Press **Shift-F** in a Geometry Nodes editor to search the configured Feature
Tool catalog and run a tool without leaving the graph. The sidebar buttons and
search results both come from the same runtime registry. Each Feature Tool
module owns one `FeatureToolSpec` that is registered with the extension.
Blender registers Shift-F in its add-on keyconfig, making the default shortcut
editable through Preferences > Keymap.

Creation from the Node Editor follows Blender's native Add behavior: the new
Feature Tool node appears at the node cursor with its reference bound and no
connections. Existing links and Group Output are left untouched. Invoking an
action-style tool from the 3D View can still perform its explicit automatic
wiring workflow.

New F-Tool does not require an active or selected object in the Node Editor.
The current edit tree is sufficient. When Blender exposes an unambiguous owner,
the reference is parented to it; otherwise the direct Object binding is created
with an unparented reference in the active collection.

See `FEATURE_TOOL_ARCHITECTURE.md` for the relationship model and catalog
definition format.

## Development

The canonical source is this directory inside No3d Dev. Local Blender 5.2 uses
a source-linked installation so code edits become available without rebuilding
or reinstalling the extension. Use **Reload No3d CAD.wip** in the `NO3D Dev`
sidebar after ordinary Python changes.

## Float attributes (local 1.0.4)

In Mesh Edit Mode, select points, edges or faces, then open **Modeling → Attribute Authoring → New Float**. Selected elements start at 1.0 and others at 0.0. Set **Value → Assign Value**, or use Value/tolerance and inclusive Range to Select, Add or Deselect by numeric values. Names are generated automatically and the field is published to the object's existing attribute collection.

In the sidebar or Attribute Palette, select a Boolean or Float point, edge or face attribute and choose **Type → Boolean** or **Float**. Type changes apply to the whole attribute, including hidden elements, regardless of the assignment scope. False and True become 0 and 1. Positive numbers become True, while zero and negative numbers become False. Use Undo to recover the original numbers after converting to Boolean. The name, domain and managed collection connections stay intact. Shared mesh users share edits. Numeric HUD labels use the existing HUD style.

## Attribute table across modes (local 1.0.6)

The Modeling attribute table remains available whenever a mesh is active. In Object Mode, choose an attribute row, set **Apply to** to **Selected elements** (the visible mesh elements retained from the last Edit Mode selection) or explicitly **All elements**, then assign a Boolean or Float value. All includes hidden elements. The table shows the value or Mixed and the affected element count. An empty selected scope is rejected; it never silently becomes All.

Object Mode also supports rename, delete, type changes, and collection publication. Creation from selected geometry and Select/Add/Deselect by value remain Edit Mode operations; their controls stay visible but disabled elsewhere. Sculpt/Paint modes allow browsing and choosing the active attribute, with writes disabled. No operation switches modes behind the user's back. Shared mesh users share attribute edits.

## Add Named Attribute (local 1.0.12)

Select a row in **Modeling → Attribute Authoring**, then choose **Add to Node Editor**. It inserts one native reader with that attribute's name and matching data type into the open Geometry Nodes group. It does not create, assign, rename, or publish mesh attributes, and it leaves existing node connections intact. The reader becomes selected and active.

From the viewport, the destination must be the single visible Geometry Nodes editor on the current screen; the node appears at its visible center. An Attribute Palette invoked inside a Geometry Nodes editor uses that editor's cursor position and current nested group. Pinned groups remain the destination even when they belong to another object: the field reads the consuming geometry, as a normal Named Attribute node does. Multiple visible editors require invoking Attribute Palette in the intended editor. No editor, missing attribute, unsupported storage type, and linked/read-only destination produce native disabled reasons.

Works in Object and Mesh Edit Mode without changing modes. Supports Boolean, Float, Integer, Vector, Color, Quaternion and Matrix fields; 8-bit integers, UV/2D vectors and byte colors map to their native reader types. String, 2D integer and 4D-vector storage are not supported. Object/Edit Mode use native undo and redo; the Edit Mode compatibility path requests a global snapshot through a transient, immediately removed datablock, leaving source meshes and attributes unchanged. No shortcut is installed.

## Separate Modeling pies (local 1.0.14)

**Feature Tools Pie** opens with the existing viewport **Command+Shift+F** shortcut. Its four actions are New F-Tool, Embed Selected as F-Tools, Split with Plane, and Mesh Line as F-Tool. The old direct Embed action is retained inside the pie and remains separately callable. The existing Node Editor Shift+F search is unchanged.

**Attribute Authoring Pie** opens with **Command+Shift+A**. Object Mode keeps the original pie. In Edit Mode, the native Split Compass uses one active selection domain on the active mesh. Use 1, 2 or 3 for vertices, edges or faces.

- **Right** lists compatible rows. Click a name to change the edit target. Click the pencil to rename that row without switching targets. Use the far-right button to update the mesh selection independently. Add is the default. Option subtracts. Shift includes Boolean rows between the last anchor and this row. Intersect and Only are explicit alternatives. Float rows open a native value or range dialog.
- **Left** offers **Rename…** even with no mesh elements selected. In the English pie, **R** opens it with the name selected. Type and click **OK**, or press Enter twice to finish editing and confirm. F2 retains its normal viewport binding. The left panel also assigns or removes selected elements from the active mask, or sets a Float value.
- **Top** selects members or non-members, or matches Float values.
- **Bottom** creates a Boolean or Float. With Nu3ds 0.6.6 enabled, Inspect reads exact values under the pointer until click or Esc. Pin keeps the overlay visible while editing.

The native pie closes after an action. Choose **Keep open** (or **All attributes** for a longer list) to combine rows in one scrolling popup. Hidden elements are excluded. Existing mesh sharing still applies. Changes use Blender undo.

Both menus have launch buttons in their Modeling section headers and are searchable by their pie names through F3. Joe confirmed Command+Shift+A to match the verified Feature Tool modifier convention. Both shortcuts are scoped to the 3D View; OS/keyboard mappings are unchanged. Add Named Attribute remains its own list button.

The Feature Tools pie is available in viewport Object Mode; the Attribute pie requires an active mesh in Object or Mesh Edit Mode. Native operator polling disables unavailable actions. Default keymaps belong to the add-on and are removed on unregister; native user edits survive reload.

## Feature Tools workbench (local1.0.7)

Expand **Modeling → Feature Tools** and select a reference or its consuming object. Search and expand reference rows to inspect modifiers, object setup and individual receiving uses. Native group selectors and inputs edit real Blender data. Select Reference/Owner and Reveal Node/Edit Group are explicit navigation actions. Revealing a group pins an existing Geometry Nodes editor; it never changes another editor type.

**Group & Sharing → Make Local Copy** isolates shared containing graphs and the selected receiving group. Nested helpers stay shared. **Reconnect Source** returns to the group recorded before copying. A reference-modifier copy changes that reference for every use that reads it. Inputs inside shared containing graphs also remain shared until explicitly isolated. Copy/reconnect requires Object Mode and supports undo. No formal global tool-definition registry is implied.

The two authoring sections collapse independently. New action native shortcut menu cycles remain an operator acceptance item.

### Attribute Nodes

In a Geometry Nodes editor with an editable tree and an active mesh, **Command+Shift+A** opens the node compass. The right side lists authored Boolean and Float attributes across mesh domains. Pick a name to activate it and reopen the actions, or use **+** to add its typed reader directly. Search **All attributes…** for longer lists. The source is the displayed object, even in a pinned editor. Insertion targets the current nested tree at the invocation point. Existing links stay intact.

- **Named Attribute** fills the name and type.
- **Wired Pair** connects a reader to Separate Geometry on the chosen domain. Float fields use a nonzero test.
- **Separate by Name** wraps this in a group with editable Name, Mesh, Selection and Inverted sockets. The type and domain stay fixed.
- **Multi-select Group** takes a snapshot of the chosen domain. Its initial checkbox follows the active attribute. Checked masks and nonzero Float fields combine by union. When Float attributes exist, Float outputs their enabled sum. Regenerate after adding or renaming attributes.

The bottom section also opens No3d Add when installed. Shift+A stays native under the default keymap.
