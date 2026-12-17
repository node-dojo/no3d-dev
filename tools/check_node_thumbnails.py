"""Run in background Blender with factory startup and --python-exit-code 1."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'extensions'))
from no3d_asset_developer import capture_thumbnail, node_assets, node_screenshot, utils, wip_sync


def check_matte():
    # Opaque magenta and green, a half-covered wire and an empty pixel.
    black = np.array([[[255, 0, 255], [0, 255, 0], [60, 90, 16], [0, 0, 0]]], 'uint8')
    white = black + np.array([[[0], [0], [127], [255]]], 'uint8')
    rgba = node_screenshot._composite_node_passes(black, white)
    assert np.allclose(rgba[0, :, 3], [1, 1, 128 / 255, 0])
    assert np.allclose(rgba[0, 2, :3], [60 / 128, 90 / 128, 16 / 128])
    for background in (0, 89, 255):
        alpha = rgba[:, :, 3:]
        rgb = rgba[:, :, :3] * alpha * 255 + background * (1 - alpha)
        assert np.allclose(rgb, black + (white - black) * (background / 255))


def check_layout():
    defaults = node_screenshot.node_render_settings(bpy.context)
    assert defaults == (0.03, 512)
    prefs = SimpleNamespace(node_render_margin=12.5, node_render_resolution=256)
    addons = {node_screenshot.__package__: SimpleNamespace(preferences=prefs)}
    context = SimpleNamespace(preferences=SimpleNamespace(addons=addons))
    assert node_screenshot.node_render_settings(context) == (0.125, 256)
    for h, w in [(16, 8), (8, 16)]:
        pixels = np.zeros((25, 22, 4), dtype=np.float32)
        pixels[1:1+h, 2:2+w] = 1
        result = node_assets._compose(pixels, 0.25, 32)
        assert result.shape == (32, 32, 4)
        y, x = np.where(result[:, :, 3])
        assert (y.min(), x.min()) == ((32-h)//2, (32-w)//2)
        assert len(y) == h * w
        assert node_assets._compose(pixels, 0.49, 64).shape == (64, 64, 4)
        result = node_assets._compose(pixels, *defaults)
        assert result.shape == (512, 512, 4)
        # A soft edge on this tiny fixture still centers on the margin.
        y, x = np.where(result[:, :, 3] >= 0.5)
        assert min(y.min(), x.min()) == 15
        assert max(y.max(), x.max()) == 496
        assert np.allclose(result[result[:, :, 3] > 0, :3], 1)

    # A one-pixel wire contributes its full coverage even between sample centers.
    wire = np.zeros((128, 128, 4), dtype=np.float32)
    wire[4] = (1, 0, 0, 1)
    resized = node_screenshot._render_square(wire, 16)
    assert np.allclose(resized[0], [1, 0, 0, 0.125])
    assert not resized[1:].any()
    # The margin is only a guide on a manually drawn square.
    with patch.object(node_screenshot, '_render_node_thumbnail', return_value=wire), \
            patch.object(node_screenshot, 'save_thumbnail') as save:
        node_screenshot._capture_and_process(context, None, None, asset=object())
        output = save.call_args.args[-1]
        assert output.shape == (256, 256, 4)
        assert np.argmax(output[:, 10, 3]) == 8


def check_default_capture():
    tree = bpy.data.node_groups.new("Thumbnail host", "GeometryNodeTree")
    group = bpy.data.node_groups.new("Thumbnail subject", "GeometryNodeTree")
    try:
        source = tree.nodes.new("GeometryNodeGroup")
        source.node_tree = group
        source.width = 280
        group.default_group_node_width = 190
        group.interface.new_socket(name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')

        def snapshot():
            return (len(bpy.data.node_groups), source.as_pointer(), source.name, source.label,
                    source.show_options, source.width, source.select, source.node_tree, group.users)

        def inspect(ctx, scratch, *, fresh_group):
            assert scratch != tree and fresh_group.id_data == scratch
            assert fresh_group.node_tree == group and fresh_group != source
            assert not fresh_group.show_options and not fresh_group.select
            assert fresh_group.width == 190 and fresh_group.outputs[0].name == "Geometry"
            assert not fresh_group.label
            return 'captured'

        for visible in (True, False):
            source.show_options = visible
            before = snapshot()
            with patch.object(node_assets, '_render_framed', inspect):
                assert node_assets.default_capture(None, source) == 'captured'
            assert snapshot() == before
            with patch.object(node_assets, '_render_framed', side_effect=RuntimeError('draw')):
                try:
                    node_assets.default_capture(None, source)
                except RuntimeError as error:
                    assert str(error) == 'draw'
                else:
                    raise AssertionError('Expected draw failure')
            assert snapshot() == before
    finally:
        bpy.data.node_groups.remove(tree)
        bpy.data.node_groups.remove(group)


def check_selection():
    tree = bpy.data.node_groups.new("Selection test", "GeometryNodeTree")
    try:
        tree.asset_mark()
        frame = tree.nodes.new('NodeFrame')
        frame.location = (-400, 100)
        value = tree.nodes.new('ShaderNodeValue')
        value.parent = frame
        value.location = (30, -40)
        value.outputs[0].default_value = 0.75
        first = tree.nodes.new('NodeReroute')
        second = tree.nodes.new('NodeReroute')
        math = tree.nodes.new('ShaderNodeMath')
        extra = tree.nodes.new('NodeReroute')
        for a, b in ((value, first), (first, second), (second, math), (value, extra)):
            tree.links.new(a.outputs[0], b.inputs[0])
        for n in tree.nodes:
            n.select = n in (value, math)
        tree.nodes.active = math
        context = SimpleNamespace(space_data=SimpleNamespace(edit_tree=tree),
                                  selected_nodes=[value, math])

        def snapshot():
            return (len(bpy.data.node_groups), tree.nodes.active.name, bool(tree.asset_data),
                    [(n.as_pointer(), n.name, n.label, tuple(n.location_absolute), n.select)
                     for n in tree.nodes],
                    [(l.from_node.name, l.to_node.name) for l in tree.links])

        def inspect(ctx, copy):
            assert copy != tree and not copy.asset_data
            assert set(copy.nodes.keys()) == {n.name for n in (value, first, second, math)}
            assert len(copy.links) == 3
            assert not copy.nodes.active and not any(n.select for n in copy.nodes)
            assert copy.nodes[value.name].location_absolute == value.location_absolute
            assert copy.nodes[value.name].outputs[0].default_value == 0.75
            return 'captured'

        before = snapshot()
        with patch.object(node_assets, '_render_framed', inspect):
            assert node_assets.capture_selection(context) == 'captured'
        assert before == snapshot()
        with patch.object(node_assets, '_render_framed', side_effect=RuntimeError('test draw')):
            try:
                node_assets.capture_selection(context)
            except RuntimeError as error:
                assert str(error) == 'test draw'
            else:
                raise AssertionError('Expected draw failure')
        assert before == snapshot()
        assert all(not n.label for n in tree.nodes)
    finally:
        bpy.data.node_groups.remove(tree)


def check_preview(tmp):
    group = bpy.data.node_groups.new("Thumbnail test", "GeometryNodeTree")
    group.asset_mark()
    root = Path(tmp)
    pixels = np.zeros((384, 384, 4), dtype=np.float32)
    pixels[80:304, 80:304, 3] = 1
    with patch.object(wip_sync, 'get_wip_folder', return_value=str(root/'wip')), \
            patch.object(bpy.utils, 'user_resource', return_value=str(root/'captures')):
        bpy.context.scene.no3d_thumbnail_clipboard = False
        for channel in (1, 0):
            pixels[:, :, channel] = 1
            previous = utils.thumbnail_preview_signature(group)
            node_screenshot.save_thumbnail(bpy.context, group, pixels)
            signature = utils.thumbnail_preview_signature(group)
            assert signature and signature != previous
            assert group['no3d_capture_thumbnail_signature'] == signature
            png = Path(group['no3d_capture_thumbnail_path'])
            exported = Path(utils.export_asset_thumbnail(group, str(root/'export')))
            assert png.read_bytes() == exported.read_bytes() == (root/'wip'/group.name/png.name).read_bytes()
    assert len(group.nodes) == 0
    bpy.data.node_groups.remove(group)


check_matte()
check_layout()
check_default_capture()
check_selection()
for original in ('Flow', 'Flow [wip]', 'Flow[wip] [NO3D]  ', 'Flow   [no3d]',
                 'Flow [no3d.wip]', 'Flow [wip.NO3D]', 'Flow (no3d)', 'Flow - wip', 'Flow WIP'):
    assert node_assets.with_suffix(original, '[no3d]') == 'Flow [no3d]'
assert node_assets.with_suffix('Flow [no3d].001', '[wip]') == 'Flow [wip].001'
assert node_assets.with_suffix('Flow.wip.003', '[wip]') == 'Flow [wip].003'
assert node_assets.with_suffix('Flow [MISUMI PART]', '[wip]') == 'Flow [MISUMI PART] [wip]'
assert node_assets.with_suffix('WIP shapes', '[no3d]') == 'WIP shapes [no3d]'
capture_thumbnail.register()
try:
    with tempfile.TemporaryDirectory() as tmp:
        check_preview(tmp)
finally:
    capture_thumbnail.unregister()
print('NODE_THUMBNAILS_OK')
