"""Blender-owned widgets, theme, focus, key capture and tooltips."""

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    IntProperty,
    StringProperty,
)

from .catalog import LABELS, MODS
from .guides import TABS
from .shortcuts import draft

SEARCH_ROWS = 11
GROUPS = 3
GROUP_ROWS = 3
DEFAULT_TAB = "PINS"
CONTEXTS = (
    ("MESH", "Mesh Edit Mode", "MESH_DATA"),
    ("OBJECT", "Object Mode", "OBJECT_DATA"),
    ("NODE", "Node Editor", "NODETREE"),
    ("UV", "UV Editor", "UV"),
    ("HERE", "Here · current context", "PIVOT_CURSOR"),
    ("OTHER", "Other contexts", "RESTRICT_SELECT_OFF"),
)


def choices(pairs):
    return [(key, label, "") for key, label in pairs]


def events(field):
    # Native event buttons write Blender's event number, not the list index.
    return [
        (e.identifier, e.name or e.identifier, "", e.value)
        for e in bpy.types.KeyMapItem.bl_rna.properties[field].enum_items
    ]


def clear_page(self, context):
    self.page = 0


def query_changed(self, context):
    self.recorded = False
    clear_page(self, context)


class NO3D_CC_PG_Entry(bpy.types.PropertyGroup):
    page: IntProperty(min=0)


class NO3D_CC_PG_View(bpy.types.PropertyGroup):
    query: StringProperty(name="Search", options={"TEXTEDIT_UPDATE"}, update=query_changed)
    recorded: BoolProperty()
    kind: EnumProperty(
        items=choices(
            [
                ("ALL", "All shortcuts"),
                ("FREE", "Unassigned"),
                ("OVERLAP", "Potential overlaps"),
                ("CHANGED", "Modified"),
                ("DISABLED", "Disabled"),
                ("COPIES", "Repeated bindings"),
            ]
        ),
        name="Filter",
        update=clear_page,
    )
    scope: EnumProperty(
        items=[(key, label, label, icon, 1 << i) for i, (key, label, icon) in enumerate(CONTEXTS)],
        options={"ENUM_FLAG"},
        name="Keymap scope",
        update=clear_page,
    )
    tab: EnumProperty(
        items=choices(
            [
                (DEFAULT_TAB, "Pins"),
                ("FAV", "Favorites"),
                ("RECENT", "Recents"),
                ("SAVED", "Saved"),
                ("GESTURES", "Gestures"),
                ("DEV", "NO3D Dev"),
            ]
        ),
        name="Collections",
    )
    page: IntProperty(min=0)
    guide_page: IntProperty(min=0)
    dev_query: StringProperty(
        name="Filter NO3D shortcuts",
        options={"TEXTEDIT_UPDATE"},
        update=lambda self, c: setattr(self, "guide_page", 0),
    )
    guide_query: StringProperty(
        name="Filter guide",
        options={"TEXTEDIT_UPDATE"},
        update=lambda self, c: setattr(self, "guide_page", 0),
    )
    pages: CollectionProperty(type=NO3D_CC_PG_Entry)
    groups: IntProperty(min=0)
    editing: BoolProperty(name="Edit collections")
    title: StringProperty(name="Collection name")
    edit: StringProperty()
    adding: BoolProperty()
    maps: CollectionProperty(type=NO3D_CC_PG_Entry)
    target: StringProperty(name="Keymap")
    key: EnumProperty(name="Key", items=events("type"))
    value: EnumProperty(name="Event", items=events("value"))
    extra: EnumProperty(name="Key held", items=events("type"))
    direction: EnumProperty(name="Direction", items=events("direction"))
    enabled: BoolProperty(name="Enabled")
    repeat: BoolProperty(name="Repeat")
    message: StringProperty()
    listening: BoolProperty()
    advanced: BoolProperty(name="Advanced")


for name, label in zip(MODS, LABELS):
    NO3D_CC_PG_View.__annotations__[name] = EnumProperty(
        name=label,
        items=[("0", "Off", "Released"), ("1", label, "Pressed"), ("-1", "Any", "Pressed or released")],
    )


def button(layout, action, text="", icon="NONE", *, ref="", arg=0, tip="", on=False, flat=False):
    b = layout.operator("wm.no3d_command_action", text=text, icon=icon, depress=on, emboss=not flat)
    b.action = action
    b.ref = ref
    b.arg = arg
    b.tip = tip or text
    return b


def page(row, obj, field, count, size):
    last = max(0, (count - 1) // size)
    number = min(last, getattr(obj, field))
    if last:
        for delta, icon in ((-1, "TRIA_LEFT"), (1, "TRIA_RIGHT")):
            if delta == 1:
                row.label(text=f"{number + 1}/{last + 1}")
            col = row.row(align=True)
            col.enabled = 0 <= number + delta <= last
            op = col.operator("wm.context_set_int", text="", icon=icon)
            op.data_path = obj.path_from_id(field)
            op.data_path = "window_manager." + op.data_path
            op.value = number + delta
    return slice(number * size, (number + 1) * size)


def command_row(layout, index, shelf, ui, ref, group=-1):
    r = index.rows.get(ref)
    row = layout.row(align=True)
    if r:
        info = f"{r.title}  ·  {r.op}\n{r.scope}  ·  {r.shortcut or 'Unassigned'}"
        count = index.copies[index.canonical[ref]]
        if count > 1:
            info += f"\n{count} identical entries · use Repeated bindings to inspect each"
        if ref in index.hints:
            info += "\n" + index.hints[ref]
        split = row.split(factor=0.45, align=True)
        command = split.row(align=True)
        row = split.row(align=True)
        if r.modal or r.missing:
            command.label(text=r.title, icon="INFO" if r.modal else "ERROR")
        else:
            button(command, "RUN", icon="PLAY", ref=ref, tip="Run in this editor\n" + info, flat=True)
            title = command.row(align=True)
            title.alignment = "LEFT"
            suffix = f" ×{count}" if count > 1 else ""
            button(title, "INSPECT", r.title + suffix, ref=ref, tip=info, flat=True)
        scope = row.row(align=True)
        scope.ui_units_x = 5
        scope.label(text=r.scope if r.stroke else "")
        keys = row.row(align=True)
        keys.ui_units_x = 5.6
        if r.modal:
            keys.label(text=r.shortcut)
        else:
            overlap = ref in index.conflicts
            icon = "HIDE_ON" if not r.active else "ERROR" if overlap else "NONE"
            button(
                keys,
                "EDIT",
                r.shortcut or "+ Assign",
                icon,
                ref=ref,
                on=ui.edit == ref,
                tip="Edit shortcut\n" + info + ("\nPossible overlap" if overlap else ""),
            )
    else:
        row.label(text=shelf.labels.get(ref, "Missing command") + " · unavailable", icon="ERROR")
    if ui.tab == "SAVED" and ui.editing and shelf.saved:
        n = group if group >= 0 else shelf.target
        dest = shelf.saved[n]
        inside = ref in dest["refs"]
        button(
            row,
            "MEMBER",
            icon="REMOVE" if inside else "ADD",
            ref=ref,
            arg=n,
            tip=("Remove from " if inside else "Add to ") + dest["name"],
        )
    fav = ref in shelf.favorites
    pin = ref in shelf.pins
    button(row, "FAV", icon="HEART", ref=ref, on=fav, tip="Remove favorite" if fav else "Favorite")
    button(
        row,
        "PIN",
        icon="PINNED" if pin else "UNPINNED",
        ref=ref,
        on=pin,
        tip="Unpin" if pin else "Pin for this session",
    )


def draw_search(col, index, shelf, ui):
    row = col.row(align=True)
    field = row.row()
    field.activate_init = True
    field.prop(ui, "query", text="", icon="VIEWZOOM", placeholder="Operator or shortcut…")
    row.operator(
        "wm.no3d_command_record", text="Press keys…" if ui.listening else "Record", icon="KEYINGSET"
    )
    button(row, "REFRESH", icon="FILE_REFRESH", tip="Refresh operators and keymaps")
    refs = index.search(ui.query, ui.scope, ui.kind, ui.recorded)
    row = col.row(align=True)
    scopes = row.row(align=True)
    selected = ui.scope
    button(scopes, "SCOPE", icon="WORLD", tip="All contexts · clear filters", on=not selected)
    for key, label, icon in CONTEXTS:
        if key == "HERE":
            scopes.separator(factor=0.4)
        button(scopes, "SCOPE", icon=icon, ref=key, tip=label, on=key in selected)
    row.separator(factor=0.5)
    row.prop(ui, "kind", text="")
    row.label(text=f"{len(refs)} found")
    visible = page(row, ui, "page", len(refs), SEARCH_ROWS)
    rows = col.column(align=True)
    if not refs:
        rows.label(text="No matches. Try All contexts or clear the filter.", icon="INFO")
    for ref in refs[visible]:
        command_row(rows, index, shelf, ui, ref)


def draw_guide(col, index, shelf, ui):
    gestures = ui.tab == "GESTURES"
    field = "guide_query" if gestures else "dev_query"
    terms = getattr(ui, field).casefold().split()
    sections = []
    for key, label, refs in index.sections[ui.tab]:
        if terms:
            refs = [
                ref
                for ref in refs
                if all(
                    term
                    in " ".join(
                        (label, *index.text[ref], index.hints.get(ref, ""), index.rows[ref].shortcut)
                    ).casefold()
                    for term in terms
                )
            ]
        if refs:
            sections.append((key, label, refs))
    header = col.row(align=True)
    header.prop(
        ui,
        field,
        text="",
        icon="VIEWZOOM",
        placeholder="Find a gesture…" if gestures else "Find a NO3D shortcut…",
    )
    header.label(text=f"{sum(len(refs) for _, _, refs in sections)} shortcuts")
    if not sections:
        col.label(text="No matching shortcuts", icon="INFO")
        return
    visible = page(header, ui, "guide_page", len(sections), 10)
    shown = sections[visible]
    expanded = sum(key not in shelf.closed for key, _, _ in shown)
    size = max(1, (6 if gestures else max(6, 16 - len(shown))) // max(1, expanded))
    for key, label, refs in shown:
        row = col.row(align=True)
        opened = key not in shelf.closed
        button(row, "FOLD", f"{label}  ({len(refs)})", "TRIA_DOWN" if opened else "TRIA_RIGHT", ref=key)
        if opened:
            show = page(row, ui.pages[key], "page", len(refs), size)
            for ref in refs[show]:
                block = col.column(align=True)
                command_row(block, index, shelf, ui, ref)
                if gestures:
                    block.label(text=index.hints[ref], icon="INFO")


def draw_collections(col, index, shelf, ui):
    tabs = col.row(align=True)
    tabs.prop(ui, "tab", expand=True)
    if ui.tab in TABS:
        draw_guide(col, index, shelf, ui)
        return
    saved = ui.tab == "SAVED"
    header = col.row(align=True)
    if ui.tab in {"PINS", "FAV"}:
        pins = ui.tab == "PINS"
        refs = shelf.pins if pins else shelf.favorites
        header.label(text=("This session" if pins else "Bookmarked") + f" · {len(refs)}")
        visible = page(header, ui.pages[ui.tab], "page", len(refs), SEARCH_ROWS)
        if refs:
            if pins:
                button(header, "CLEAR", "Clear", tip="Clear session pins")
            else:
                button(header, "GATHER", "Pin all")
        rows = col.column(align=True)
        for ref in refs[visible]:
            command_row(rows, index, shelf, ui, ref)
        if not refs:
            col.label(
                text="Pin results to gather a temporary set."
                if pins
                else "Use the heart to keep commands across sessions.",
                icon="UNPINNED" if pins else "HEART",
            )
        if pins and refs:
            row = col.row(align=True)
            row.prop(ui, "title", text="", placeholder="Collection name (optional)")
            button(row, "SAVE", "Save collection", "ADD")
        return

    sections = shelf.sections(ui.tab)
    if saved:
        header.label(text=f"{len(sections)} collections")
        visible = page(header, ui, "groups", len(sections), GROUPS)
        header.prop(ui, "editing", text="Done" if ui.editing else "Edit", toggle=True, icon="GREASEPENCIL")
        if not sections:
            col.label(text="Save a set from Current pins to start.", icon="BOOKMARKS")
    else:
        header.label(text="Changes observed between refreshes", icon="TIME")
        visible = slice(0, GROUPS)
        button(header, "GATHER", "Pin all")
    for n, (key, label, refs) in enumerate(sections):
        if n not in range(*visible.indices(len(sections))):
            continue
        opened = key not in shelf.closed
        row = col.row(align=True)
        button(row, "FOLD", f"{label}  ({len(refs)})", "TRIA_DOWN" if opened else "TRIA_RIGHT", ref=key)
        if saved:
            if ui.editing:
                button(
                    row,
                    "TARGET",
                    icon="GREASEPENCIL",
                    arg=n,
                    on=n == shelf.target,
                    tip="Add search results to " + label,
                )
                button(row, "DELETE", icon="TRASH", arg=n, tip="Delete this saved collection")
            button(row, "GATHER", icon="PINNED", arg=n, tip="Add this collection to pins")
        for action, delta, icon in [("UP", -1, "TRIA_UP"), ("DOWN", 1, "TRIA_DOWN")]:
            arrow = row.row(align=True)
            arrow.enabled = 0 <= n + delta < len(sections)
            button(arrow, action, icon=icon, arg=n, tip="Move section " + action.lower())
        if opened:
            rows = col.column(align=True)
            if not refs:
                rows.label(text="No commands yet" if saved else "No changes observed")
            pager = ui.pages[key]
            size = (
                GROUP_ROWS
                if sum(k not in shelf.closed for k, _, _ in sections[visible]) > 1
                else SEARCH_ROWS - 2
            )
            show = page(row, pager, "page", len(refs), size)
            for ref in refs[show]:
                command_row(rows, index, shelf, ui, ref, n)
    if saved and sections and ui.editing:
        col.label(text="Search adds to " + shelf.saved[shelf.target]["name"], icon="ADD")


def draw_editor(box, index, ui):
    r = index.rows[ui.edit]
    row = box.row(align=True)
    row.label(text=r.title + "  ·  " + r.op, icon="KEYINGSET")
    count = index.copies[index.canonical[r.ref]]
    if count > 1:
        box.label(text=f"Editing item {r.number} only · {count} equivalent bindings", icon="INFO")
    if r.stroke and not ui.adding:
        button(row, "ADD", "Additional shortcut", "ADD", ref=r.ref)
    button(row, "CLOSE", icon="X", tip="Cancel editing")
    row = box.row(align=True)
    if ui.adding:
        row.prop_search(ui, "target", ui, "maps", text="Keymap")
    else:
        row.label(text=r.scope)
    row.operator(
        "wm.no3d_command_record", text="Press keys…" if ui.listening else "Record", icon="REC"
    ).editing = True
    for mod, label in zip(MODS, LABELS):
        if mod == "hyper" and not ui.advanced and ui.hyper == "0":
            continue
        value = getattr(ui, mod)
        button(
            row,
            "MOD",
            label + (" *" if value == "-1" else ""),
            ref=mod,
            on=value != "0",
            tip="Toggle " + label,
        )
    row.prop(ui, "key", text="")
    row.prop(ui, "value", text="")
    row.prop(ui, "enabled")
    row = box.row(align=True)
    row.prop(ui, "advanced", toggle=True, icon="TRIA_DOWN" if ui.advanced else "TRIA_RIGHT")
    if ui.advanced:
        for mod, label in zip(MODS, LABELS):
            row.prop(ui, mod, text=label)
        row = box.row(align=True)
        row.prop(ui, "key", text="Key", event=True)
        row.prop(ui, "extra")
        row.prop(ui, "direction")
        row.prop(ui, "repeat")
        row = box.row(align=True)
    km = index.maps.get(ui.target) if ui.adding else r.km
    overlaps = index.overlaps(km, draft(ui), "" if ui.adding else r.ref) if km and ui.enabled else []
    if overlaps:
        button(
            row,
            "LOOKUP",
            f"Possible overlap · {overlaps[0].title} ({len(overlaps)})",
            "ERROR",
            tip="Show all matches in Search",
        )
    else:
        row.label(text="No same-key overlap found" if ui.key != "NONE" else "Choose a key")
    if not ui.adding:
        if r.modified and not r.custom:
            button(row, "RESTORE", "Restore default", "LOOP_BACK")
        if r.custom:
            button(row, "REMOVE", "Remove", "X")
        elif not r.modified:
            row.label(text="Uncheck Enabled to disable")
    button(row, "CLOSE", "Cancel")
    button(row, "APPLY", "Apply shortcut", "CHECKMARK")


def draw(layout, index, shelf, ui):
    layout.operator_context = "INVOKE_DEFAULT"
    split = layout.split(factor=0.5)
    draw_search(split.box().column(), index, shelf, ui)
    draw_collections(split.box().column(), index, shelf, ui)
    if ui.edit in index.rows:
        draw_editor(layout.box(), index, ui)
    row = layout.row()
    row.label(text="NO3D  /  Command Center", icon="VIEWZOOM")
    row.label(text=ui.message or "Play to run  ·  Click a shortcut to edit  ·  Esc to close")
