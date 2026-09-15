"""Run with factory Blender --background --python."""
import bpy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
from no3d_nu3ds.measure import source_points,extrema
obj=bpy.context.object;mod=obj.modifiers.new('Measurement test','NODES')
g=bpy.data.node_groups.new('Measurement test','GeometryNodeTree');mod.node_group=g
g.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
out=g.nodes.new('NodeGroupOutput');curve=g.nodes.new('GeometryNodeCurvePrimitiveCircle')
inst=g.nodes.new('GeometryNodeGeometryToInstance');transform=g.nodes.new('GeometryNodeTransform')
transform.inputs['Translation'].default_value=(10,0,0);transform.inputs['Scale'].default_value=(3,2,1)
g.links.new(curve.outputs[0],inst.inputs[0]);g.links.new(inst.outputs[0],transform.inputs['Geometry']);g.links.new(transform.outputs[0],out.inputs[0])
dg=bpy.context.evaluated_depsgraph_get();lo,hi=extrema(source_points(obj,dg,'FINAL'))
assert abs(lo.x-7)<1e-5 and abs(hi.x-13)<1e-5,(lo,hi)
assert abs((hi-lo).y-4)<1e-5
assert not source_points(obj,dg,'MESH')
assert len(source_points(obj,dg,'ORIGINAL'))==8
print('MEASUREMENT_SOURCES_OK')
