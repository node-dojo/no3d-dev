import bpy as b, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import no3d_scene as m
bar=m.TOPBAR_HT_upper_bar
original=bar.draw_right
m.register()
def names():
    return {n.as_pointer():(n.name,n.label) for t in [*b.data.node_groups,*(w.node_tree for w in b.data.worlds if w.node_tree)] for n in t.nodes}
before=names()
old=b.context.scene
for i in range(2):
    assert b.ops.scene.new_no3d()=={'FINISHED'}
    s=b.context.scene
    print(s,s.world,s.view_settings.look,s.unit_settings.length_unit)
    assert not s.objects and s.world.name.startswith(m.WORLD)
    assert abs(s.unit_settings.scale_length-.001)<1e-8 and s.eevee.use_raytracing
    assert all(a.spaces.active.clip_end==111000 for a in b.context.screen.areas if a.type=='VIEW_3D')
    assert names().items()>=before.items()
    before=names()
    if not i: first=s.world
assert first!=s.world and first.node_tree.nodes[1].node_tree==s.world.node_tree.nodes[1].node_tree
assert b.ops.scene.new(type='NEW')=={'FINISHED'} and b.context.scene.unit_settings.scale_length==1
b.context.window.scene=s
m.unregister()
assert bar.draw_right is original
print('SCENE_OK',len(before),flush=True)
cam=b.data.objects.new('Test',b.data.cameras.new('Test'))
s.collection.objects.link(cam)
s.camera=cam
cam.location.z=6
b.ops.mesh.primitive_uv_sphere_add()
b.ops.object.shade_smooth()
s.render.resolution_x=160
s.render.resolution_y=96
s.render.resolution_percentage=100
s.render.filepath='/tmp/no3d-scene-check.png'
s.eevee.taa_render_samples=2
b.ops.render.render(write_still=True)
