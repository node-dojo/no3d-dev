"""Staged changes to the effective user key configuration only."""

from .catalog import MODS, Stroke


def prepare(ui, index, command, adding=False):
    ui.edit = command.ref
    ui.adding = adding or not command.km
    ui.target = (
        command.scope
        if command.km
        else next(
            (
                m
                for m in ("Mesh", "Object Mode", "Node Editor", "UV Editor", "3D View", "Window")
                if m in index.context and m in index.maps
            ),
            "Window",
        )
    )
    stroke = command.stroke or Stroke("NONE", (0,) * len(MODS))
    ui.key = stroke.key
    ui.value = stroke.value
    ui.extra = stroke.extra
    ui.direction = stroke.direction
    ui.repeat = command.repeat
    ui.enabled = command.active
    for mod, value in zip(MODS, stroke.mods):
        setattr(ui, mod, str(value))


def draft(ui):
    return Stroke(ui.key, tuple(int(getattr(ui, m)) for m in MODS), ui.value, ui.extra, ui.direction)


def assign(item, stroke, active, repeat):
    item.type = stroke.key
    item.value = stroke.value
    item.direction = stroke.direction
    item.key_modifier = stroke.extra
    item.any = False
    for mod, v in zip(MODS, stroke.mods):
        setattr(item, mod, v)
    item.active = active
    item.repeat = repeat


def change(context, index, ui, action):
    configs = context.window_manager.keyconfigs
    command = index.rows[ui.edit]
    km, item = command.resolve(configs) if command.km else (None, None)
    if action == "RESTORE":
        km.restore_item_to_default(item)
    elif action == "REMOVE":
        km.keymap_items.remove(item)
    else:
        stroke = draft(ui)
        if stroke.key == "NONE":
            raise ValueError("Choose or record a shortcut first")
        if ui.adding:
            name, space, region = index.maps[ui.target]
            km = configs.user.keymaps.find(name, space_type=space, region_type=region)
            if not km or km.is_modal:
                raise ValueError("Refresh the keymap list and choose a non-modal map")
            item = (
                km.keymap_items.new_from_item(item)
                if item
                else km.keymap_items.new(command.op, stroke.key, stroke.value)
            )
        try:
            assign(item, stroke, ui.enabled, ui.repeat)
        except Exception:
            if ui.adding:
                km.keymap_items.remove(item)
            else:
                assign(item, command.stroke, command.active, command.repeat)
            raise
    context.preferences.is_dirty = True
    configs.update()
