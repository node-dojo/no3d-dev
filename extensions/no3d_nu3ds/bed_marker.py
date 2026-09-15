"""Fixed lettering and arrow on the print-bed plane; no scene objects."""
import math
from array import array
import blf
import imbuf
import gpu
from mathutils import Vector
from gpu_extras.batch import batch_for_shader

# Raster at a fixed resolution; physical dimensions never depend on the view.
RASTER_EM=128
textures={}
shader=None


def raster(fid,tracking):
    blf.size(fid,RASTER_EM)
    pen=0.;glyphs=[]
    for letter in 'FRONT':
        width,_=blf.dimensions(fid,letter)
        glyphs.append((letter,pen));pen+=width*tracking
    pen-=width*(tracking-1)
    margin=RASTER_EM//4
    width=math.ceil(pen)+2*margin;height=RASTER_EM+2*margin
    image=imbuf.new((width,height))
    try:
        blf.color(fid,1,1,1,1);blf.disable(fid,blf.ROTATION)
        with blf.bind_imbuf(fid,image):
            for letter,advance in glyphs:
                blf.position(fid,margin+advance,margin,0);blf.draw_buffer(fid,letter)
        with image.with_buffer() as data:pixels=bytes(data.cast('B'))
        return pixels,width,height,pen,margin
    finally:image.free()


def texture(fid,tracking):
    key=(fid,tracking)
    if key not in textures:
        pixels,width,height,advance,margin=raster(fid,tracking)
        alpha=array('f',(v/255 for v in pixels[3::4]))
        buffer=gpu.types.Buffer('FLOAT',len(alpha),alpha)
        tex=gpu.types.GPUTexture((width,height),format='R8',data=buffer)
        # IDs can be reused after unloading fonts; runtime clears this cache then.
        if len(textures)>=16:textures.pop(next(iter(textures)))
        textures[key]=(tex,width,height,advance,margin)
    return textures[key]


def geometry(points,em,advance,width,height,margin):
    """All coordinates belong to the bed, independent of camera/viewport state."""
    left,right=points[0],points[1]
    bed_width=(right-left).length;bed_depth=(points[2]-left).length
    units=em/RASTER_EM
    # Uniformly shrink only to fit a physically small bed, never to fit a view.
    fit=min(1.,bed_width*.8/(width*units),bed_depth*.6/((height+RASTER_EM)*units))
    units*=fit;em*=fit
    cx=(left.x+right.x)*.5;y=left.y;z=left.z
    tip=Vector((cx,y+em*.3,z));tail=tip+Vector((0,em*.65,0))
    head=em*.22
    arrow=[tail,tip,tip,tip+Vector((-head*.6,head,0)),tip,tip+Vector((head*.6,head,0))]
    origin=Vector((cx-(advance*.5+margin)*units,tail.y+em*.2-margin*units,z))
    quad=[origin,origin+Vector((width*units,0,0)),origin+Vector((width*units,height*units,0)),origin+Vector((0,height*units,0))]
    return quad,arrow


def draw(points,cfg,scene,fid,line,color,line_width):
    global shader
    # 0.5 mm per nominal font-size unit; FRONT retains the 2x size multiplier.
    unit=scene.unit_settings.scale_length
    if scene.unit_settings.system=='NONE' or unit<=0:return
    tex,width,height,advance,margin=texture(fid,cfg.tracking)
    quad,arrow=geometry(points,2*cfg.text_size*.0005/unit,advance,width,height,margin)
    if shader is None:
        interface=gpu.types.GPUStageInterfaceInfo('nu3ds_bed_text_interface')
        interface.smooth('VEC2','uv')
        info=gpu.types.GPUShaderCreateInfo()
        info.vertex_in(0,'VEC3','position');info.vertex_in(1,'VEC2','texCoord')
        info.vertex_out(interface);info.fragment_out(0,'VEC4','fragColor')
        info.push_constant('MAT4','viewProjectionMatrix');info.push_constant('VEC4','color')
        info.sampler(0,'FLOAT_2D','image')
        info.vertex_source('void main(){uv=texCoord;gl_Position=viewProjectionMatrix*vec4(position,1.0);}')
        info.fragment_source('void main(){fragColor=vec4(color.rgb,color.a*texture(image,uv).r);}')
        shader=gpu.shader.create_from_info(info)
    batch=batch_for_shader(shader,'TRIS',{'position':quad,'texCoord':[(0,0),(1,0),(1,1),(0,1)]},indices=[(0,1,2),(0,2,3)])
    shader.bind();shader.uniform_float('viewProjectionMatrix',gpu.matrix.get_projection_matrix()@gpu.matrix.get_model_view_matrix())
    shader.uniform_float('color',color);shader.uniform_sampler('image',tex)
    batch.draw(shader)
    line(arrow,color,line_width)


def clear():
    global shader
    textures.clear();shader=None
