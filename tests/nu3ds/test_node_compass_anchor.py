"""Headless regression for native pie re-entry. Stand in for the OS pointer and popup."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'extensions'))
from no3d_cad_wip import node_compass as pie


class Layout:
    def menu_pie(self):
        return self

    def label(self, **kwargs):
        pass

    def menu(self, *args, **kwargs):
        pass

    def row(self, **kwargs):
        return self

    def operator(self, idname, **kwargs):
        button = NS()
        if idname == 'node.no3d_attribute_choose':
            buttons[kwargs['text']] = button
        return button


buttons = {}
positions = []
window = NS()
window.cursor_warp = lambda x, y: setattr(window, 'pointer', (x, y))
cursor = Mock()
ctx = NS(active_object=bpy.context.object, window=window, space_data=NS(cursor_location_from_region=cursor))
mesh = ctx.active_object.data
for i in range(10):
    mesh.attributes.new(f'Row {i}', 'BOOLEAN', 'EDGE')
mesh.attributes.active = mesh.attributes['Row 4']


def invoke(mode, **props):
    assert mode == 'INVOKE_DEFAULT'
    props.setdefault('first_row', -1)
    op = NS(properties=NS(is_property_set=lambda k: k in props), **props)
    x, y = window.pointer
    event = NS(mouse_x=x, mouse_y=y, mouse_region_x=x-30, mouse_region_y=y-60)
    return pie.NODE_OT_no3d_attribute_pie.invoke(op, ctx, event)


def draw(mode, name):
    assert name == 'NO3D_MODELING_MT_node_compass'
    positions.append(window.pointer)
    buttons.clear()
    pie.NO3D_MODELING_MT_node_compass.draw(NS(layout=Layout()), ctx)
    return {'INTERFACE'}


def click(label, point, result=None):
    window.pointer = point
    op = buttons[label]
    if result:
        op.attribute = result
    op.properties = NS(is_property_set=lambda key: hasattr(op, key))
    assert pie.NODE_OT_no3d_attribute_choose.execute(op, ctx) == {'INTERFACE'}
    assert window.pointer == point
    assert pie._drawing.get() == (None, -1)


ops = NS(wm=NS(call_menu_pie=draw), node=NS(no3d_attribute_pie=invoke))
with patch.object(pie, 'bpy', NS(ops=ops, types=bpy.types)), \
     patch.object(pie.compass, 'section', lambda layout, width: layout):
    window.pointer = (350, 480)
    invoke('INVOKE_DEFAULT')
    initial = list(buttons)
    click('Row 6', (620, 425))
    click('Row 2', (609, 505))
    assert list(buttons) == initial and mesh.attributes.active.name == 'Row 2'
    click('All attributes…', (685, 413), 'Row 9')
    assert 'Row 9' in buttons and 'Row 2' not in buttons
    assert positions == [(350, 480)] * 4
    cursor.assert_called_once_with(320, 420)
    # Exercise Blender's registered property transfer, including zero coordinates.
    bpy.utils.register_class(pie.NODE_OT_no3d_attribute_choose)
    try:
        window.pointer = (685, 421)
        assert bpy.ops.node.no3d_attribute_choose(
            'EXEC_DEFAULT', attribute='Row 7', anchor=(0, 480), first_row=5
        ) == {'INTERFACE'}
        assert positions[-1] == (0, 480) and window.pointer == (685, 421)
        assert mesh.attributes.active.name == 'Row 7'
    finally:
        bpy.utils.unregister_class(pie.NODE_OT_no3d_attribute_choose)
    window.pointer = (800, 600)
    invoke('INVOKE_DEFAULT')
    assert positions[-1] == (800, 600)
    cursor.assert_called_with(770, 540)
    with patch.object(ops.wm, 'call_menu_pie', side_effect=RuntimeError('cancelled')):
        try:
            click('Row 8', (960, 540))
        except RuntimeError:
            assert window.pointer == (960, 540) and pie._drawing.get() == (None, -1)
        else:
            raise AssertionError('Expected popup error')
print('NODE_COMPASS_ANCHOR_OK')
