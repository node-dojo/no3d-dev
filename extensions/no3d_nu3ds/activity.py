"""Read-only operation/dimension tracking, independent of GPU draw callbacks."""
import time
from dataclasses import dataclass,field
import bpy
from . import config,measure

@dataclass
class ChangeTracker:
    signature: object=None
    previous: tuple=()
    previous_labels: tuple=()
    baseline: tuple=()
    baseline_labels: tuple=()
    operation: frozenset=field(default_factory=frozenset)
    axes: set=field(default_factory=set)
    until: float=0
    last_completed: object=None

    def update(self,signature,dims,labels,operations,completed,now,hold):
        dims=tuple(dims);labels=tuple(labels);operations=frozenset(operations)
        if self.signature!=signature or not self.previous:
            self.signature=signature;self.previous=dims;self.previous_labels=labels
            self.baseline=dims;self.baseline_labels=labels;self.operation=operations
            self.axes.clear();self.until=0;self.last_completed=completed
            return ()
        def changed(base,base_labels):
            return {i for i in range(3) if labels[i]!=base_labels[i] and abs(dims[i]-base[i])>max(abs(base[i])*1e-6,1e-7)}
        if operations:
            if not self.operation or not self.operation.intersection(operations):
                self.baseline=self.previous;self.baseline_labels=self.previous_labels;self.axes.clear()
            self.axes.update(changed(self.baseline,self.baseline_labels));self.until=0
        elif self.operation:
            self.axes.update(changed(self.baseline,self.baseline_labels))
            if not changed(self.baseline,self.baseline_labels):self.axes.clear()  # Cancel/back to start.
            self.until=now+hold
        elif completed!=self.last_completed:
            self.axes=changed(self.previous,self.previous_labels);self.until=now+hold
        elif changed(self.previous,self.previous_labels):
            # RNA numeric edits need not create a modal or a new history entry.
            delta=changed(self.previous,self.previous_labels)
            self.axes=self.axes|delta if now<self.until else delta
            self.until=now+hold
        elif now>=self.until:self.axes.clear()
        self.operation=operations;self.previous=dims;self.previous_labels=labels;self.last_completed=completed
        return tuple(sorted(self.axes)) if operations or now<self.until else ()

states={}
mouse={}
observers={}
native_edges={}
serial=0

def clear():
    global serial
    serial+=1;states.clear();mouse.clear();observers.clear()
    for lease in list(native_edges.values()):release_edges(lease)
    native_edges.clear()


def release_edges(lease):
    try:
        overlay=lease['overlay']
        # Preserve a user's manual change made while this mode was active.
        if overlay.show_extra_edge_length==lease['last']:overlay.show_extra_edge_length=lease['original']
    except ReferenceError:pass


def own_edges(key,overlay):
    lease=native_edges.get(key)
    if lease is None:
        lease={'overlay':overlay,'original':overlay.show_extra_edge_length,'last':False,'overridden':False}
        native_edges[key]=lease;overlay.show_extra_edge_length=False
    elif overlay.show_extra_edge_length!=lease['last']:
        lease['original']=overlay.show_extra_edge_length;lease['overridden']=True
    return not lease['overridden']


def editing_operators(window):
    found=[]
    for op in window.modal_operators:
        # Blender can retain empty RNA slots briefly after a modal is unregistered.
        if op is None:continue
        name=op.bl_idname.lower().replace('_ot_','.')
        root=name.split('.')[0]
        if 'nu3ds' in name:continue
        if root in {'transform','mesh','object','curve','curves','sculpt'} or ('UNDO' in getattr(op,'bl_options',set()) and root not in {'view3d','wm','screen'}):
            found.append((op.as_pointer(),name))
    return frozenset(found)


def completed_operator(wm):
    if not wm.operators:return None
    op=wm.operators[-1]
    return (op.as_pointer(),op.bl_idname)


def signature(c,settings):
    objects=c.objects_in_mode if c.mode=='EDIT_MESH' else c.selected_objects
    return (c.scene.as_pointer(),c.view_layer.as_pointer(),c.workspace.as_pointer(),c.mode,settings.target,settings.measurement_source,
            c.active_object.as_pointer() if c.active_object else 0,tuple(sorted(o.as_pointer() for o in objects)),c.scene.frame_current)


def read(key):
    row=states.get(key)
    return row if row and row.get('active') else None


def cursor(c):
    point=mouse.get(c.window.as_pointer())
    if point is None:return None
    x,y=point[0]-c.region.x,point[1]-c.region.y
    return (x,y) if 0<=x<c.region.width and 0<=y<c.region.height else None


def watch(c,operations):
    """Attach above a newly started native modal, passing every event through."""
    global serial
    key=c.window.as_pointer();current=observers.get(key)
    if current and current['operations']==operations:return
    serial+=1
    observers[key]={'token':serial,'operations':operations}
    try:
        result=bpy.ops.wm.nu3ds_edit_cursor('INVOKE_DEFAULT',token=serial)
        if 'RUNNING_MODAL' not in result:observers.pop(key,None)
    except RuntimeError:observers.pop(key,None)


def poll():
    from . import runtime
    wm=bpy.context.window_manager
    if not wm or not hasattr(wm,'nu3ds'):return .05
    if not states and not native_edges and not observers and not any(
            s.visible and s.settings.dimensions_during_edits for s in wm.nu3ds.sessions):
        return .25
    now=time.monotonic();live=set();edit_live=set();completed=completed_operator(wm)
    for window in wm.windows:
        operations=editing_operators(window)
        if not operations:observers.pop(window.as_pointer(),None)
        for area in window.screen.areas:
            if area.type!='VIEW_3D':continue
            key=f'{window.as_pointer()}:{area.as_pointer()}'
            session=next((s for s in wm.nu3ds.sessions if s.key==key),None)
            if not session or not session.visible or not session.settings.dimensions_during_edits or not area.spaces.active.overlay.show_overlays:continue
            if key in runtime.preview.sessions and not session.settings.dimension_pin:continue
            if window.screen.is_animation_playing:continue
            region=next((r for r in area.regions if r.type=='WINDOW'),None)
            if region is None:continue
            with bpy.context.temp_override(window=window,area=area,region=region):
                c=bpy.context
                if c.mode not in {'OBJECT','EDIT_MESH'}:continue
                settings=session.settings;sig=signature(c,settings);live.add(key)
                row=states.setdefault(key,{'tracker':ChangeTracker(),'axes':(),'active':False,'sample_key':None,'data':None})
                sample_key=(sig,runtime.revision,settings.edit_edge_space)
                # Edit BMesh changes are not always published to the depsgraph mid-modal.
                if row['sample_key']!=sample_key or (operations and c.mode=='EDIT_MESH') or row.get('operations')!=operations:
                    row['data']=measure.snapshot(c,settings,edit_mesh=True);row['sample_key']=sample_key
                    moving=any(name.startswith('transform.') or 'extrude' in name for _,name in operations)
                    row['edges']=measure.edit_edges(c,settings,moving)
                    row['operations']=operations
                row['draw_edges']=own_edges(key,c.space_data.overlay) if c.mode=='EDIT_MESH' else True
                if c.mode=='EDIT_MESH':edit_live.add(key)
                data=row['data'];was_active=row['active']
                if data is None:
                    row['tracker']=ChangeTracker();row['axes']=()
                else:
                    labels=measure.dimension_values(data,c.scene,settings)
                    row['axes']=row['tracker'].update(sig,data['dims'],labels,operations,completed,now,settings.edit_result_hold)
                row['active']=bool(data is not None and (operations or row['axes']))
                if operations:watch(c,operations)
                if was_active or row['active']:area.tag_redraw()
    for key in set(states)-live:states.pop(key,None)
    for key in list(native_edges):
        if key not in edit_live:
            release_edges(native_edges.pop(key))
    # Observers exit on their own next event, without consuming that event.
    windows_with_activity={int(key.split(':')[0]) for key in live}
    for key in set(observers)-windows_with_activity:observers.pop(key,None)
    return .05


def register():
    if not bpy.app.background and not bpy.app.timers.is_registered(poll):bpy.app.timers.register(poll,first_interval=.05,persistent=True)


def unregister():
    clear()
    if bpy.app.timers.is_registered(poll):bpy.app.timers.unregister(poll)
