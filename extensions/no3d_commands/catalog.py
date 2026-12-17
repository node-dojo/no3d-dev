"""Immutable observations. Never retain Blender keymap pointers across updates."""

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

import bpy

from . import guides

MODS = ("ctrl", "alt", "shift", "oskey", "hyper")
LABELS = ("Ctrl", "Alt", "Shift", "Cmd", "Hyper")
ALIASES = {
    "control": "ctrl",
    "option": "alt",
    "command": "cmd",
    "oskey": "cmd",
    "return": "ret",
    "enter": "ret",
    "escape": "esc",
    "delete": "del",
    "lmb": "leftmouse",
    "mmb": "middlemouse",
    "rmb": "rightmouse",
}
DIGITS = ["ZERO", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE"]
KEY_NAMES = {p.identifier: p.name for p in bpy.types.KeyMapItem.bl_rna.properties["type"].enum_items}
KEY_ALIASES = {name.casefold().replace(" ", ""): k for k, name in KEY_NAMES.items()}
KEY_ALIASES.update({str(i): k for i, k in enumerate(DIGITS)})
KEY_ALIASES.update({k.lower(): k for k in KEY_NAMES})


def code(value):
    return hashlib.blake2s(repr(value).encode(), digest_size=10).hexdigest()


def properties(props):
    """Read only explicitly configured arguments, including nested macro steps."""
    result = {}
    if props is None:
        return result
    for p in props.bl_rna.properties:
        name = p.identifier
        if name == "rna_type":
            continue
        if p.type == "POINTER":
            obj = getattr(props, name, None)
            if isinstance(obj, bpy.types.OperatorProperties):
                nested = properties(obj)
                if nested:
                    result[name] = nested
        elif props.is_property_set(name):
            val = getattr(props, name)
            if getattr(p, "is_array", False):
                val = tuple(val)
            result[name] = val
    return result


def signature(values):
    def freeze(v):
        if isinstance(v, dict):
            return tuple((k, freeze(x)) for k, x in sorted(v.items()))
        if isinstance(v, set):
            return tuple(sorted(v))
        return v

    return code(freeze(values))


def map_key(km):
    return (km.name, km.space_type, km.region_type)


@dataclass(frozen=True)
class Stroke:
    key: str
    mods: tuple
    value: str = "PRESS"
    extra: str = "NONE"
    direction: str = "ANY"

    @classmethod
    def read(cls, item):
        return cls(
            item.type, tuple(getattr(item, m) for m in MODS), item.value, item.key_modifier, item.direction
        )

    def label(self):
        return " ".join(
            [label for label, v in zip(LABELS, self.mods) if v == 1]
            + [("Plus" if self.key == "PLUS" else KEY_NAMES.get(self.key) or self.key)]
        )

    def matches(self, other):
        return self.key == other.key and all(a == b or -1 in (a, b) for a, b in zip(self.mods, other.mods))

    def intersects(self, other):
        return (
            self.matches(other)
            and self.extra == other.extra
            and (self.value == other.value or "ANY" in (self.value, other.value))
            and (self.direction == other.direction or "ANY" in (self.direction, other.direction))
        )


def parse(text):
    text = text.casefold().translate(
        str.maketrans({"⌘": " cmd ", "⌃": " ctrl ", "⌥": " alt ", "⇧": " shift "})
    )
    parts = [ALIASES.get(t, t) for t in re.split(r"[+\s]+", text.strip()) if t]
    mods = tuple(int(label.lower() in parts) for label in LABELS)
    key = "".join(t for t in parts if t not in {x.lower() for x in LABELS})
    if key in KEY_ALIASES:
        return Stroke(KEY_ALIASES[key], mods)


def contexts(area, mode):
    result = {"Window", "Screen", "Screen Editing"}
    if area == "VIEW_3D":
        result.update(
            [
                "3D View",
                "3D View Generic",
                {
                    "EDIT_MESH": "Mesh",
                    "OBJECT": "Object Mode",
                    "EDIT_CURVE": "Curve",
                    "EDIT_ARMATURE": "Armature",
                    "POSE": "Pose",
                    "PAINT_WEIGHT": "Weight Paint",
                    "PAINT_VERTEX": "Vertex Paint",
                    "PAINT_TEXTURE": "Image Paint",
                }.get(mode, mode.title()),
            ]
        )
    elif area == "IMAGE_EDITOR":
        result.add("Image")
        if mode == "EDIT_MESH":
            result.add("UV Editor")
    else:
        result.add(
            {
                "NODE_EDITOR": "Node Editor",
                "GRAPH_EDITOR": "Graph Editor",
                "DOPESHEET_EDITOR": "Dopesheet",
                "SEQUENCE_EDITOR": "Sequencer",
            }.get(area, area.title().replace("_", " "))
        )
    return result


def related(a, b):
    if a == b or a[0] == "Window" or b[0] == "Window":
        return True
    modes = {
        "Mesh",
        "Object Mode",
        "Sculpt",
        "Pose",
        "Armature",
        "Curve",
        "Weight Paint",
        "Vertex Paint",
        "Image Paint",
    }
    return any(x[0] in {"3D View", "3D View Generic"} and y[0] in modes for x, y in ((a, b), (b, a)))


def variant(props):
    if not props:
        return ""
    if "name" in props and isinstance(props["name"], str):
        return props["name"].split("_MT_")[-1].replace("_", " ").title()
    for k in ("affect", "mode", "type", "action", "data_path", "value"):
        if k in props:
            return str(props[k]).replace("_", " ").title()
    return ""


@dataclass(frozen=True)
class Command:
    ref: str
    op: str
    title: str
    km: tuple = ()
    number: int = 0
    args: str = ""
    stroke: Stroke = None
    shortcut: str = ""
    active: bool = True
    modified: bool = False
    custom: bool = False
    missing: bool = False
    modal: bool = False
    repeat: bool = False
    package: str = ""
    mode: str = ""

    @property
    def scope(self):
        return self.km[0] if self.km else "Unassigned"

    def resolve(self, configs):
        km = configs.user.keymaps.find(self.scope, space_type=self.km[1], region_type=self.km[2])
        item = km.keymap_items.from_id(self.number) if km else None
        if (
            item is None
            or item.idname != self.op
            or self.args != signature(properties(item.properties))
            or self.stroke != Stroke.read(item)
            or self.active != item.active
            or self.repeat != item.repeat
        ):
            raise ValueError("Binding changed outside this window. Refresh to see the current assignment.")
        return km, item


def operators():
    names = {}
    for category in dir(bpy.ops):
        group = getattr(bpy.ops, category)
        for name in dir(group):
            try:
                rna = getattr(group, name).get_rna_type()
                names[category + "." + name] = rna.name or name.replace("_", " ").title()
            except (KeyError, AttributeError, RuntimeError, ReferenceError):
                continue
    for helper in ("wm.no3d_command_action", "wm.no3d_command_record"):
        names.pop(helper, None)
    return names


def snapshot(configs):
    configs.update()
    names = operators()
    seen = Counter()
    assigned = set()
    rows = []
    for km in configs.user.keymaps:
        key = map_key(km)
        for item in km.keymap_items:
            modal = km.is_modal
            op = item.propvalue if modal else item.idname
            if not op:
                continue
            missing = not modal and op not in names
            try:
                props = properties(item.properties)
                digest = signature(props)
            except (RuntimeError, AttributeError, ReferenceError, KeyError, TypeError, ValueError):
                props = {}
                digest = "unresolved"
                missing = True
            title = op.replace("_", " ").title() if modal else names.get(op, op)
            detail = variant(props)
            if detail and detail.casefold() not in title.casefold():
                title += " · " + detail
            identity = (op, key, digest, modal)
            ref = code((identity, seen[identity]))
            seen[identity] += 1
            if not modal:
                assigned.add(op)
            stroke = Stroke.read(item)
            rows.append(
                Command(
                    ref,
                    op,
                    title,
                    key,
                    item.id,
                    digest,
                    stroke,
                    item.to_string() or stroke.label(),
                    item.active,
                    item.is_user_modified,
                    item.is_user_defined,
                    missing,
                    modal,
                    item.repeat,
                    guides.owner(op, props) if not modal else "",
                    props.get("mode", "") if op == "gpencil.annotate" else "",
                )
            )
    rows.extend(Command(code(op), op, title) for op, title in names.items() if op not in assigned)
    return names, rows


def fuzzy(needle, hay):
    pos = 0
    for ch in needle:
        pos = hay.find(ch, pos) + 1
        if not pos:
            return False
    return True


def context_tags(r, here):
    """Use actual editor keymaps, or operator namespaces for unassigned commands."""
    tags = {"HERE" if here else "OTHER"}
    name = r.scope
    if name == "Mesh" or name.startswith("3D View Tool: Edit Mesh,"):
        tags.add("MESH")
    if name in {"Object Mode", "Object Non-modal"} or name.startswith("3D View Tool: Object,"):
        tags.add("OBJECT")
    if name.startswith("Node ") or (r.km and r.km[1] == "NODE_EDITOR"):
        tags.add("NODE")
    if name.startswith(("UV ", "Image Editor Tool: Uv,", "Image Editor Tool: UV,")):
        tags.add("UV")
    if not r.km:
        prefix = r.op.partition(".")[0].upper()
        if prefix in {"MESH", "OBJECT", "NODE", "UV"}:
            tags.add(prefix)
    return tags


class Index:
    def __init__(self, configs, area, mode):
        self.names, rows = snapshot(configs)
        self.rows = {r.ref: r for r in rows}
        self.canonical = {}
        self.copies = Counter()
        unique = {}
        for r in rows:
            # Never discard the original items. The Copies filter can expose them individually.
            identity = (r.op, r.km, r.args, r.stroke, r.active, r.repeat, r.modal, r.custom, r.modified)
            if r.args == "unresolved":
                identity = (r.ref,)
            primary = unique.setdefault(identity, r)
            self.canonical[r.ref] = primary.ref
            self.copies[primary.ref] += 1
        self.sections, self.hints = guides.build(unique.values(), configs, KEY_NAMES)
        self.context = contexts(area, mode)
        self.maps = {km.name: map_key(km) for km in configs.user.keymaps if not km.is_modal}
        self.by_key = defaultdict(list)
        self.by_op = defaultdict(list)
        self.text = {}
        self.tags = {}
        self._last_search = None
        for r in rows:
            if r.stroke and r.active and not r.modal and self.canonical[r.ref] == r.ref:
                self.by_key[r.stroke.key].append(r)
            self.by_op[r.op].append(r)
            self.tags[r.ref] = context_tags(r, r.scope in self.context)
            self.text[r.ref] = (r.title.casefold(), r.op.casefold(), r.scope.casefold())
        self.conflicts = {
            r.ref
            for r in unique.values()
            if r.active and r.stroke and not r.modal and self.overlaps(r.km, r.stroke, r.ref)
        }

    def overlaps(self, km, stroke, exclude=""):
        return [
            r
            for r in self.by_key.get(stroke.key, ())
            if r.ref != self.canonical.get(exclude, exclude)
            and related(km, r.km)
            and r.stroke.intersects(stroke)
        ]

    def search(self, query, scope, kind, recorded=False):
        params = (query, frozenset(scope), kind, recorded)
        if self._last_search and self._last_search[0] == params:
            return self._last_search[1]
        text = " ".join(query.casefold().split())
        chord = parse(text)
        strict = recorded or (chord and any(chord.mods))
        terms = text.split()
        matches = []
        for r in self.rows.values():
            if kind == "COPIES":
                if self.copies[self.canonical[r.ref]] < 2:
                    continue
            elif self.canonical[r.ref] != r.ref:
                continue
            here = r.scope in self.context
            if scope and self.tags[r.ref].isdisjoint(scope):
                continue
            if kind == "FREE" and r.stroke or kind == "CHANGED" and not (r.modified or r.custom):
                continue
            if kind == "OVERLAP" and r.ref not in self.conflicts or kind == "DISABLED" and r.active:
                continue
            title, op, context = self.text[r.ref]
            if chord and r.stroke and r.stroke.matches(chord):
                score = 0
            elif strict:
                continue
            elif not text or text in {title, op, title.partition(" · ")[0]}:
                score = 1
            elif title.startswith(text):
                score = 2
            elif all(
                t in title or t in op or t in context or t in self.hints.get(r.ref, "").casefold()
                for t in terms
            ):
                score = 3
            elif len(terms) == 1 and (fuzzy(text, title) or fuzzy(text, op.split(".")[-1])):
                score = 4
            else:
                continue
            matches.append(
                (score, not here, not r.active, r.modal, r.missing, not r.stroke, title, context, r.ref)
            )
        matches.sort()
        result = [m[-1] for m in matches]
        self._last_search = (params, result)
        return result
