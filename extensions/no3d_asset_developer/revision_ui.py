"""Selection-bound node revision controls in the existing Asset Manager panel."""
from pathlib import Path
import bpy
from bpy.props import IntProperty, StringProperty
from . import node_versions as versions, revision_store as store


def selection(context):
    area = context.area
    space = context.space_data
    if area and area.type == 'FILE_BROWSER':
        asset = getattr(context, 'asset', None)
        local = getattr(asset, 'local_id', None)
        if versions.eligible(local):
            return local
        path = getattr(asset, 'full_library_path', '')
        if path:
            sources = [g for g in bpy.data.node_groups if versions.eligible(g)
                       and versions.get(g, 'mode') == 'owner'
                       and store.current(versions.package(g)).resolve() == Path(path).resolve()]
            return sources[0] if len(sources) == 1 else None
        return None
    if area and area.type == 'NODE_EDITOR':
        tree = getattr(space, 'node_tree', None)
        return tree if versions.eligible(tree) else None
    obj = context.active_object
    mod = getattr(getattr(obj, 'modifiers', None), 'active', None)
    g = getattr(mod, 'node_group', None)
    return g if versions.eligible(g) else None


def packages(_self, _context, _edit):
    root = versions.requested_root()
    if root.is_dir():
        return sorted(p.name for p in root.iterdir() if not p.is_symlink() and p.is_dir()
                      and not p.name.startswith('.') and (p / (p.name + '.blend')).is_file())
    return []


class NO3D_AD_OT_node_revision(bpy.types.Operator):
    bl_idname = 'asset.no3d_node_revision'
    bl_label = 'Node Asset Revision'
    bl_description = 'Checkpoint, update, fork or restore the selected node asset'
    mode: StringProperty(options={'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    source_uid: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    folder: StringProperty(name='Asset folder', search=packages, options={'SKIP_SAVE'})
    title: StringProperty(name='Library asset name', options={'SKIP_SAVE'})
    previous: StringProperty(name='Earlier scene group', description='Optional old copy of this asset', options={'SKIP_SAVE'})
    number: IntProperty(name='Restore revision', min=1, default=1, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.mode == 'SYNC':
            return 'Sync now and keep this exact version when you next edit the asset'
        return cls.bl_description

    @classmethod
    def poll(cls, context):
        return selection(context) is not None

    def invoke(self, context, event):
        g = selection(context)
        self.source, self.source_uid = g.name, str(g.session_uid)
        self.folder, self.title = versions.binding(g)
        if self.mode == 'VARIANT':
            self.folder = g.name
            self.title = g.name
        if self.mode in {'UPDATE','VARIANT','RESTORE'}:
            return context.window_manager.invoke_props_dialog(self, width=450)
        return self.execute(context)

    def draw(self, context):
        self.layout.label(text='Source · ' + self.source)
        if self.mode in {'UPDATE','VARIANT'}:
            self.layout.prop(self,'folder')
            self.layout.prop(self,'title')
        if self.mode == 'UPDATE':
            self.layout.prop_search(self,'previous',bpy.data,'node_groups')
        if self.mode == 'RESTORE':
            self.layout.prop(self,'number')

    def execute(self, context):
        g = bpy.data.node_groups.get(self.source) if self.source else selection(context)
        if not versions.eligible(g) or (self.source_uid and self.source_uid != str(g.session_uid)):
            self.report({'ERROR'}, 'Selected authoring group changed')
            return {'CANCELLED'}
        try:
            if self.mode == 'SHOW':
                path = Path(versions.STATUS.get(g.session_uid, ('',str(versions.package(g))))[1])
                if (path / 'Versions').is_dir():
                    path = path / 'Versions'
                if not path.is_dir():
                    raise ValueError('No checkpoint on disk yet')
                return bpy.ops.wm.path_open(filepath=str(path))
            if self.mode == 'RESTORE':
                msg = versions.restore(g, self.number)
            elif self.mode in {'UPDATE','VARIANT'}:
                if not self.folder.strip() or not self.title.strip():
                    raise ValueError('Choose a folder and a library name')
                old = bpy.data.node_groups.get(self.previous) if self.previous else None
                if self.previous and (old is None or old == g or old.library):
                    raise ValueError('Choose a separate local group as the previous working copy')
                dest = store.child(versions.requested_root(), self.folder)
                if self.mode == 'UPDATE' and not store.current(dest).is_file():
                    raise ValueError('Select an existing WIP asset package')
                msg = versions.checkpoint(g, target=self.folder, title=self.title,
                                          explicit=True, variant=self.mode=='VARIANT')
                if old and msg.startswith('Synced to WIP'):
                    versions.remember_reference(old,g)
            else:
                msg = versions.checkpoint(g)
            self.report({'WARNING'} if 'failed' in msg.lower() else {'INFO'}, msg)
            for window in context.window_manager.windows:
                for area in window.screen.areas:
                    area.tag_redraw()
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


def controls(layout, context):
    g = selection(context)
    if not g:
        return
    box = layout.box()
    box.label(text=g.name, icon='NODETREE')
    msg, path = versions.STATUS.get(g.session_uid, ('', ''))
    if not msg:
        folder = versions.package(g)
        state = store.history(folder)
        if state.get('current'):
            msg = f"Library revision {state['current']['revision']}"
    if msg:
        box.label(text=msg)
        if ('pending' in msg or 'Draft' in msg or 'failed' in msg) and path:
            box.label(text=path)
    for actions in [(('SYNC','Save Version Now'),('SHOW','Show Versions')),
                    (('UPDATE','Update Existing'),('VARIANT','Keep as Variant'),('RESTORE','Restore'))]:
        row=box.row(align=True)
        for action, label in actions:
            row.operator(NO3D_AD_OT_node_revision.bl_idname, text=label).mode = action


class NO3D_AD_PT_node_versions(bpy.types.Panel):
    bl_label = 'Asset Versions'
    bl_idname = 'NO3D_AD_PT_node_versions'
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'UI'
    bl_category = 'NO3D Dev'

    @classmethod
    def poll(cls, context):
        return selection(context) is not None

    def draw(self, context):
        controls(self.layout, context)


def register():
    bpy.utils.register_class(NO3D_AD_OT_node_revision)
    bpy.utils.register_class(NO3D_AD_PT_node_versions)


def unregister():
    bpy.utils.unregister_class(NO3D_AD_PT_node_versions)
    bpy.utils.unregister_class(NO3D_AD_OT_node_revision)
