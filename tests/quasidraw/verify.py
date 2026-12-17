"""Run in a dedicated Blender process with --enable-event-simulate."""
from pathlib import Path
import bpy, sys, traceback, os
if '--enable-event-simulate' not in sys.argv or bpy.data.filepath or bpy.data.is_dirty:
    raise RuntimeError('Run only in a dedicated clean UI process with --enable-event-simulate.')
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_quasidraw as q
q.register()
w = bpy.context.window_manager.windows[0]
a = max((a for a in w.screen.areas if a.type == 'VIEW_3D'), key=lambda a:a.width*a.height)
r = next(r for r in a.regions if r.type == 'WINDOW')
x,y = r.x+r.width//2, r.y+r.height//2
scene=w.scene
scene.annotation=None
events=[]
def key(t,v='PRESS',dx=0,dy=0,alt=False):
    events.append((t,v,dx,dy,alt))
def move(dx,dy=0):
    key('MOUSEMOVE','NOTHING',dx,dy)
def up(t,dx=0,dy=0):
    key(t,'RELEASE',dx,dy)
def check(tag):
    events.extend([None]*3+[tag])
key('ESC');up('ESC')
for i in range(8):move(i)
key('D');check('hold')
key('F');key('LEFTMOUSE');move(8,-60);up('LEFTMOUSE',8,-60);up('F')
move(0);key('LEFTMOUSE');move(30);key('S','PRESS',30);move(90);up('S',90);up('LEFTMOUSE',90);up('D',90)
check('stroke')
key('D');key('LEFTMOUSE','PRESS',0,80,True);move(30,95);move(80,80);up('LEFTMOUSE',80,80);up('D')
check('line')
key('D');key('C');up('C');up('D');key('RET');up('RET')
check('converted')
key('D');key('RIGHTMOUSE','PRESS',15,-10);move(15,10);up('RIGHTMOUSE',15,10);up('D')
check('erased')
key('D');key('F');key('RIGHTMOUSE');move(24,-100);up('RIGHTMOUSE',24,-100);up('F')
key('RIGHTMOUSE','PRESS',30,80);up('RIGHTMOUSE',30,80);up('D')
check('fade')
check('undo')
check('redo')
key('D');key('LEFTMOUSE');move(20);key('F','PRESS',20);move(32,-20);up('F',32,-20);move(52,-20);up('D',52,-20);up('LEFTMOUSE',52,-20)
check('resume')
key('D');key('C');up('D');key('ESC');up('ESC')
check('cancel')
def verify(tag):
    if tag in ('undo','redo'):
        with bpy.context.temp_override(window=w, area=a, region=r):
            getattr(bpy.ops.ed,tag)()
        assert len(w.scene.annotation.layers)==(1 if tag=='undo' else 2)
        print('CHECK',tag,flush=True)
        return
    layer=q.ink.active(w.scene)
    print('CHECK', tag, len(q.running), q.brushes,layer,flush=True)
    if tag=='hold':
        assert len(q.running)==1
        return
    assert not q.running
    strokes=layer.frames[0].strokes
    print('DATA',layer.thickness,layer.annotation_opacity,[len(s.points) for s in strokes],flush=True)
    if tag=='stroke':
        assert layer.thickness==5 and abs(layer.annotation_opacity-.7)<.001 and len(strokes)==1
        assert len(strokes[0].points)==3
    if tag=='line':
        assert len(strokes)==2 and len(strokes[-1].points)==2
    if tag=='converted':
        obj=next(o for o in scene.objects if o.type=='GREASEPENCIL' and o.name.startswith(layer.info))
        dest=obj.data.layers[0]
        pts=dest.frames[0].drawing.strokes[0].points
        assert abs(dest.opacity-.7)<.001 and len(strokes)==2 and pts[0].radius>0
        assert (pts[0].position-strokes[0].points[0].co).length < .0001
    if tag in ('resume','cancel'):
        assert len(strokes)==2 and layer.thickness==8
        assert len([o for o in w.scene.objects if o.type=='GREASEPENCIL' and o.name.startswith(layer.info)])==1
    if tag=='erased':
        assert len(strokes)==1
    if tag=='fade':
        assert len(strokes)==0 and len(scene.annotation.layers)==2
        assert abs(scene.annotation.layers[1].annotation_opacity-.35)<.001
def tick():
    try:
        if not events:
            q.unregister()
            print('NATIVE_OK',flush=True)
            os._exit(0)
        e=events.pop(0)
        if isinstance(e,str):
            verify(e)
        elif e:
            t,v,dx,dy,alt=e
            w.event_simulate(type=t,value=v,x=x+dx,y=y+dy,alt=alt)
        return .055
    except Exception:
        traceback.print_exc()
        os._exit(1)
bpy.app.timers.register(tick,first_interval=1.5)
