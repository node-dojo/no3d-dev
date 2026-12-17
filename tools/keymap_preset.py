"""Clean a Blender-generated .py keymap preset without executing its code.

Run python3 tools/keymap_preset.py original.py cleaned.py for exact repeats.
In Blender, export_clean(bpy.context.window_manager, destination) also omits
bindings supplied by enabled add-ons. Use the same add-ons on the destination.
Both paths create a new file. Neither changes the current configuration.
"""

import argparse
import ast
from pathlib import Path
from tempfile import TemporaryDirectory


def identity(value):
    """Include the exact scalar type, even for bool vs int, and property order."""
    if isinstance(value, dict):
        return tuple((k, identity(v)) for k, v in sorted(value.items())), "dict"
    if isinstance(value, (tuple, list)):
        return tuple(map(identity, value)), type(value).__name__
    if isinstance(value, set):
        return frozenset(map(identity, value)), "set"
    return value, type(value).__name__


def clean(source, supplied=()):
    """Keep the first full binding in each map, preserving Blender's formatting."""
    root = ast.parse(source)
    data = next(
        node.value
        for node in root.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(t, ast.Name) and t.id == "keyconfig_data" for t in node.targets
        )
    )
    starts = [0]
    for line in source.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    pieces = []
    cursor = removed = 0
    for entry in data.elts:
        name, options, content = ast.literal_eval(entry)
        block = entry.elts[2]
        items = block.values[[ast.literal_eval(k) for k in block.keys].index("items")]
        seen = set()
        kept = []
        for row, node in zip(content["items"], items.elts):
            key = identity((name, options, row))
            if key not in seen and key not in supplied:
                seen.add(key)
                start = starts[node.lineno - 1] + node.col_offset
                end = starts[node.end_lineno - 1] + node.end_col_offset
                kept.append(source[start:end])
        if len(kept) == len(items.elts):
            continue
        removed += len(items.elts) - len(kept)
        pieces.append(source[cursor : starts[items.lineno - 1] + items.col_offset + 1])
        pieces.extend(item + b",\n    " for item in kept)
        cursor = starts[items.end_lineno - 1] + items.end_col_offset - 1
    pieces.append(source[cursor:])
    return b"".join(pieces), removed


def bindings(config, *, edits_only=False):
    """Use the same event and nested property serializers as Blender's exporter."""
    from bl_keymap_utils import io

    for km in config.keymaps:
        options = {"space_type": km.space_type, "region_type": km.region_type}
        if km.is_modal:
            options["modal"] = True
        for item in km.keymap_items:
            if edits_only and not (item.is_user_modified or item.is_user_defined):
                continue
            op = item.propvalue if km.is_modal else item.idname
            event = ast.literal_eval(io.kmi_args_as_data(item))
            attrs = io._kmi_attrs_or_none(0, item)
            row = (op, event, ast.literal_eval("{" + attrs + "}") if attrs else None)
            yield identity((km.name, options, row))


def export_clean(wm, destination, *, all_keymaps=True):
    """Write a new preset without copying unchanged add-on defaults into it.

    Use all maps for a snapshot including the active preset and Blender's
    additional maps. Pass False for Blender's edited-map export behavior.
    """
    from bl_keymap_utils import io

    configs = wm.keyconfigs
    configs.update()
    supplied = set(bindings(configs.addon))
    supplied.difference_update(bindings(configs.user, edits_only=True))
    with TemporaryDirectory() as folder:
        path = Path(folder) / "keymap.py"
        io.keyconfig_export_as_data(
            wm, configs.active, str(path), all_keymaps=all_keymaps
        )
        output, removed = clean(path.read_bytes(), supplied)
    with Path(destination).open("xb") as stream:
        stream.write(output)
    return removed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    output, removed = clean(args.source.read_bytes())
    with args.destination.open("xb") as stream:
        stream.write(output)
    print(f"Removed {removed} exact repeats.")
