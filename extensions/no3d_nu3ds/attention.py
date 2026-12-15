"""Transient presentation priority; never changes saved visibility or geometry."""
import time
focus={}
def mark(window):
    focus[window.as_pointer()]=time.monotonic()+1.5

def category(names,attribute_recent=False):
    names=tuple(names)
    geometry=any(n.startswith(('transform.','mesh.','curve.','sculpt.')) and not ('attribute' in n or 'modeling' in n) for n in names)
    if geometry:return 'GEOMETRY'
    if attribute_recent or any('attribute' in n for n in names):return 'ATTRIBUTE'
    return 'IDLE'

def context(window):
    names=[op.bl_idname.lower().replace('_ot_','.') for op in window.modal_operators if op is not None]
    return category(names,time.monotonic()<focus.get(window.as_pointer(),0))

def visible(element,mode,attribute_pin=False,dimension_pin=False,manual_peek=False):
    if element=='attribute_labels':return attribute_pin or mode=='ATTRIBUTE'
    if element in {'object_dimensions','dimension_tooltip'} and mode=='ATTRIBUTE':return dimension_pin or manual_peek
    return True
