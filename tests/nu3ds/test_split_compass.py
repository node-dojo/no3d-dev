"""Exercise the actual Modeling and Nu3ds operators in disposable Blender."""
from pathlib import Path
import sys
import time

import bpy
import bmesh

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_cad_wip as modeling
import no3d_nu3ds as hud

a = modeling.attributes
p = hud.preview
c = bpy.context
modeling.register()
hud.register()
area = next(v for v in c.screen.areas if v.type=='VIEW_3D')
region = next(v for v in area.regions if v.type=='WINDOW')


def check(d):
    bpy.ops.mesh.select_mode(type='VERT' if d=='POINT' else d)
    bpy.ops.mesh.select_all(action='DESELECT')
    mesh = c.object.data
    bm = bmesh.from_edit_mesh(mesh)
    seq = a.sequence(bm,d)
    names = [d+' '+n for n in ('A','B','C','Range')]
    for name in names[:3]:
        seq.layers.bool.new(name)
    seq.layers.float.new(names[-1])
    seq.index_update()
    seq.ensure_lookup_table()
    for i,e in enumerate(seq):
        for name,indices in zip(names,({0,1,5},{1,2,5},{3,4,5})):
            e[seq.layers.bool[name]] = i in indices
        e[seq.layers.float[names[-1]]] = (-2,.12,.45,.8,1.5,6)[min(i,5)]
    seq[5].hide_set(True)
    a.finish(c)
    mesh.attributes.active = mesh.attributes[names[0]]
    keep = [(x.name,x.data_type,x.domain) for x in mesh.attributes]

    def selected():
        return {e.index for e in seq if e.select and not e.hide}

    def select(i,mode,expected,**kwargs):
        result = bpy.ops.mesh.nu3ds_attribute_select(attribute_name=names[i],mode=mode,**kwargs)
        assert result=={'FINISHED'} and selected()==expected,(d,mode,expected,selected())
        assert mesh.attributes.active.name==names[0] and seq[5].hide
        if d in {'EDGE','FACE'}:
            assert {v for v in bm.verts if v.select}=={v for e in seq if e.select for v in e.verts}
        if d=='FACE':
            assert {e for e in bm.edges if e.select}=={e for f in seq if f.select for e in f.edges}

    assert modeling.compass.snapshot(c).name==names[0]
    select(0,'REPLACE',{0,1})
    select(1,'ADD',{0,1,2})
    select(1,'INTERSECT',{1,2})
    select(0,'SUBTRACT',{2})
    select(2,'REPLACE',{0,1,2,3,4},range_anchor=names[0])
    select(0,'REPLACE',{e.index for e in seq if not e.hide}-{0,1},value=False)
    select(3,'REPLACE',{1,2,3},match='RANGE',minimum=.1,maximum=.85)
    assert bpy.ops.mesh.no3d_compass_row(name=names[1],combine=False)=={'FINISHED'}
    assert selected()=={1,2,3} and mesh.attributes.active.name==names[1]
    assert bpy.ops.mesh.no3d_compass_row(name=names[2],combine=True)=={'FINISHED'}
    assert selected()=={1,2,3,4} and mesh.attributes.active.name==names[1]
    group = a.publish(c.object,names[1])
    before = [(node.name,node.label) for node in group.nodes],[(l.from_node.name,l.to_socket.identifier) for l in group.links]
    for value in (True,False):
        bpy.ops.mesh.nu3ds_attribute_assign(value=value)
        assert all(bool(e[seq.layers.bool[names[1]]])==value for e in seq if e.select and not e.hide)
        assert seq[5][seq.layers.bool[names[1]]]
        assert before==([(n.name,n.label) for n in group.nodes],[(l.from_node.name,l.to_socket.identifier) for l in group.links])
    flags = [(e.hide,e.select) for e in seq]
    for name in (names[0],names[-1]):
        mesh.attributes.active = mesh.attributes[name]
        assert bpy.ops.view3d.nu3ds_attribute_preview(action='FLASH')=={'FINISHED'}
        state,info = p.current(c,{})
        pos,values,colors,limits = p.extract(mesh,info)
        assert len(pos)==len(colors) and len(pos)>0
        assert len(values)==sum(not e.hide for e in seq)*(2 if d=='FACE' else 1)
        assert [(e.hide,e.select) for e in seq]==flags
        assert keep==[(x.name,x.data_type,x.domain) for x in mesh.attributes]
        if name==names[-1]:
            assert limits[0]==-2 and limits[1]>=1.5
        assert p.current(c,{p.key(c):True}) is None
        c.space_data.overlay.show_overlays=False
        assert p.current(c,{}) is None
        c.space_data.overlay.show_overlays=True
        state.until=time.monotonic()-.1
        p.prune(c.window_manager)
        assert not p.sessions
    assert bpy.ops.view3d.nu3ds_attribute_preview(action='TOGGLE')=={'FINISHED'}
    assert bpy.ops.view3d.nu3ds_unpin_attribute.poll()
    assert bpy.ops.view3d.nu3ds_unpin_attribute()=={'FINISHED'}
    assert not p.sessions
    # A row pencil targets that row even with no elements selected.
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.mesh.no3d_compass_row(name=names[1],combine=False)
    for name in (names[-1], names[1]):
        renamed = name + ' renamed'
        for old,new in ((name,renamed),(renamed,name)):
            assert bpy.ops.mesh.nu3ds_attribute_rename(attribute_name=old,name=new)=={'FINISHED'}
            assert new in mesh.attributes and old not in mesh.attributes
            active = new if name == names[1] else names[1]
            assert modeling.compass.snapshot(c).name == active
            assert modeling.compass.draft(c).anchor == active
            assert not selected()
    bpy.ops.mesh.reveal(select=False)
    print('DOMAIN_OK',d)


with c.temp_override(area=area,region=region):
    bpy.ops.object.mode_set(mode='EDIT')
    for domain in ('POINT','EDGE','FACE'):
        check(domain)
    c.tool_settings.mesh_select_mode=(True,True,False)
    assert not modeling.compass.snapshot(c).domain and p.target(c) is None
    c.tool_settings.mesh_select_mode=(False,False,True)
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.nu3ds_attribute_new(temporary_preview=True)
    assert not c.window_manager.nu3ds.sessions
    assert p.sessions
    bpy.ops.object.mode_set(mode='OBJECT')
    p.prune(c.window_manager)
    assert not p.sessions
    hud.unregister()
    bpy.ops.object.mode_set(mode='EDIT')
    assert not modeling.compass.available()
    assert bpy.ops.mesh.no3d_compass_row(name='FACE B',combine=True)=={'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
modeling.unregister()
print('SPLIT_COMPASS_OK')
