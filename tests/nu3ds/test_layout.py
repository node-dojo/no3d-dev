"""Geometry/typography contracts for the approved Canvas visual pass."""
import sys, math, tempfile, os
from pathlib import Path
from mathutils import Vector
import bpy
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_nu3ds as addon
from no3d_nu3ds import layout, measure, runtime, config

base=[Vector((400+(i&1)*120-((i>>1)&1)*90, 300+(i&1)*50+((i>>1)&1)*70+((i>>2)&1)*160)) for i in range(8)]
for zoom in (.2, 1, 10):
    points=[p*zoom for p in base]
    hull, outer=layout.outline(points, 12)
    assert len(hull)==6  # Both interior projected corners must disappear.
    for i,p in enumerate(hull):
        q=hull[(i+1)%len(hull)];delta=(q-p).normalized();normal=Vector((delta.y,-delta.x))
        assert abs((outer[i]-p).dot(normal)-12)<.002
        assert abs((outer[(i+1)%len(hull)]-q).dot(normal)-12)<.002
    edges=list(layout.silhouette_edges(points,measure.EDGES,hull,outer))
    assert {e[2] for e in edges}=={0,1,2}
    assert all(e[3] in outer and e[4] in outer for e in edges)
    for a,b,axis,pa,pb,normal in edges:
        for aligned in (False,True):
            pos,angle,bounds=layout.label_placement(pa,pb,normal,55,13,8,aligned)
            assert -math.pi/2<=angle<=math.pi/2
            tangent=Vector((math.cos(angle),math.sin(angle)));up=Vector((-tangent.y,tangent.x))
            corners=[pos,pos+tangent*55,pos+up*13,pos+tangent*55+up*13]
            assert min((c-pa).dot(normal) for c in corners)>7.99
    ticks=layout.corner_ticks(outer,5)
    assert all(abs((ticks[i+1]-ticks[i]).length-5)<.002 for i in range(0,len(ticks),2))
for degrees in range(-180,181):
    angle=math.radians(degrees)
    assert -math.pi/2<=layout.upright_angle(Vector((math.cos(angle),math.sin(angle))))<=math.pi/2
assert layout.outline([Vector((0,0))]*8,10)==([],[])

with tempfile.TemporaryDirectory() as temp:
    os.environ['NO3D_NU3DS_LIBRARY']=str(Path(temp)/'bookmarks.json')
    addon.register()
    try:
        area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
        region=next(r for r in area.regions if r.type=='WINDOW')
        with bpy.context.temp_override(area=area,region=region):
            c=bpy.context;s=config.session(c).settings
            assert s.font_weight=='400' and abs(s.tracking-1.2)<1e-5 and s.label_backing==0
            assert s.edge_text and s.full_edges and s.match_bed_style
            for weight in range(100,901,100):
                s.font_weight=str(weight);assert runtime.font(s)>0
            s.font_weight='400'
            runtime.typography.housekeeping(c.window_manager,immediate=True)
            controls=config.session(c).font_controls
            assert {a.tag for a in controls}=={'ROND','wght'}
            assert next(a.value for a in controls if a.tag=='ROND')==100
            next(a for a in controls if a.tag=='wght').value=575
            next(a for a in controls if a.tag=='ROND').value=20
            runtime.typography.housekeeping(c.window_manager,immediate=True)
            assert config.encode(s)['font_variations']=={'ROND':20,'wght':575}
            assert Path(runtime.typography.resolved_path(s)).exists()
            from fontTools.ttLib import TTFont
            with TTFont(runtime.typography.resolved_path(s)) as instance:assert 'fvar' not in instance
            next(a for a in config.session(c).font_controls if a.tag=='wght').value=5000
            assert next(a.value for a in config.session(c).font_controls if a.tag=='wght')==900
            saved=config.encode(s);config.apply(s,saved)
            assert config.encode(s)['font_variations']==saved['font_variations']
            assert bpy.ops.wm.nu3ds_bookmark(action='SAVE')=={'FINISHED'}
            bookmark=config.ensure(c).bookmarks[-1].state_id
            s.font_variations='{}'
            assert bpy.ops.wm.nu3ds_recall(state_id=bookmark)=={'FINISHED'}
            assert config.encode(s)['font_variations']==saved['font_variations']
            runtime.typography.housekeeping(c.window_manager,immediate=True)
            assert next(a.value for a in config.session(c).font_controls if a.tag=='ROND')==20
            another=Path('/Users/joebowers/Library/Fonts/Tiny5-Regular[BLED,ESIZ,ROND].ttf')
            if another.exists():
                s.font_path=str(another)
                runtime.typography.housekeeping(c.window_manager,immediate=True)
                with TTFont(another) as actual:
                    assert {a.tag for a in config.session(c).font_controls}=={a.axisTag for a in actual['fvar'].axes}
                assert len(config.session(c).font_controls)==3
            s.font_variations='{}'
            s.font_path='';c.scene.unit_settings.system='METRIC';c.scene.unit_settings.scale_length=.001
            for target in ('ACTIVE','SELECTION'):
                s.target=target;data=measure.snapshot(c,s)
                values=measure.dimension_values(data,c.scene,s)
                s.bracket_gap=70
                assert values==measure.dimension_values(data,c.scene,s)
                assert values==tuple(measure.format_length(x,c.scene,s) for x in data['dims'])
            color=runtime.axis_color(c,s,0)
            assert tuple(color[:3])==tuple(c.preferences.themes[0].user_interface.axis_x)
            width=runtime.text_metrics(c,s,'X 110.00 mm')[0]
            s.tracking=1.4
            assert runtime.text_metrics(c,s,'X 110.00 mm')[0]>width
            assert config.encode(s)['font_identity']['axes']['ROND']==100
        print('NU3DS_VISUAL_TEST_OK: zoom-invariant clearance, outer corners, real axis edges, upright rotated bounds, shared values, theme colors, rounded fonts and tracking')
    finally:
        addon.unregister()
