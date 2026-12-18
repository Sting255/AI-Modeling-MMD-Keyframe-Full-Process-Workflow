import sys
import json
import time
import subprocess
from tempfile import NamedTemporaryFile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools / 'render_lib'))
import moderngl as gl
from PIL import Image

folder = tools.parent / '制作'
scene = bpy.context.scene
fps = scene.render.fps / scene.render.fps_base
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
toon = '--toon' in args
native = scene.get('native_60', False)
release = '--final' in args
draft = '--camera-preview' in args
if draft and (not release or '--audit' in args or '--ss' in args):
    raise ValueError('Camera preview requires --final without --audit or --ss')
if release:
    if not native or not toon or 'native_physics_start' not in scene:
        raise ValueError('Final lighting needs native physics and --toon')
    sys.path.insert(0, str(tools))
    import final_look
if native and '--side' in args:
    scene.camera.location = (7.6, -.9, 1.55)
    scene.camera.rotation_euler = (Vector((0., .4, .88))-scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.lens = 44.
if toon and not native and scene.get('dance_version') != 17:
    raise ValueError('--toon 需要原生60帧或第十七版工程')
if '--v17' in args and scene.get('dance_version') != 17:
    raise ValueError('--v17 需要第十七版工程')
if '--v16' in args and scene.get('dance_version') != 16:
    raise ValueError('--v16 需要第十六版工程')
if '--v15' in args and scene.get('dance_version') != 15:
    raise ValueError('--v15 需要第十五版工程')
if '--v14' in args and scene.get('dance_version') != 14:
    raise ValueError('--v14 需要第十四版工程')
if '--v13' in args and scene.get('dance_version') != 13:
    raise ValueError('--v13 需要第十三版工程')
if '--v12' in args and scene.get('dance_version') != 12:
    raise ValueError('--v12 需要第十二版工程')
width, height = (1920, 1080) if '--small' not in args else (960, 540)
if draft:
    width, height = 768, 432
portrait = None
if '--portrait' in args:
    width, height = height, width
    with np.load(tools.parent/'portrait.npz') as camera_track:
        portrait = dict(camera_track)
output_size = width, height
if release and '--ss' in args:
    width, height = width*3//2, height*3//2
context = gl.create_standalone_context(require=430, **({'backend':'egl'} if '--egl' in args else {}))
print('Renderer', context.info['GL_RENDERER'], flush=True)
context.depth_func = '<='
context.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
scene.render.resolution_x, scene.render.resolution_y = width, height
scene.render.resolution_percentage = 100
textures = {}
material_path = Path(bpy.data.filepath).parent/'materials.json'
material_values = json.loads(material_path.read_text('utf8')) if '--egl' in args and material_path.exists() else {}


def matrix(shader, name, value):
    shader[name].write(np.asarray(value, dtype='f').T.copy())


def image_texture(image):
    path = bpy.path.abspath(image.filepath)
    if path not in textures:
        with Image.open(path) as source:
            rgba = source.convert('RGBA').transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            tex = context.texture(rgba.size, 4, rgba.tobytes())
            tex.build_mipmaps()
            tex.anisotropy = 4
            textures[path] = tex
    return textures[path]


def array(items, attribute, count, dtype='f'):
    values = np.empty(len(items) * count, dtype)
    items.foreach_get(attribute, values)
    return values.reshape(-1, count)


shadow_sampling = '''
uniform sampler2DShadow shades;
uniform mat4 sunlight;

float keyVisibility(vec3 point, float bias, float spread){
    vec3 projected=(sunlight*vec4(point,1.)).xyz*.5+.5;
    projected.z-=bias;
    vec2 radius=vec2(spread)/vec2(textureSize(shades,0));
    return .36*texture(shades,projected)
        +.16*(texture(shades,projected+vec3(radius.x,0.,0.))
             +texture(shades,projected-vec3(radius.x,0.,0.))
             +texture(shades,projected+vec3(0.,radius.y,0.))
             +texture(shades,projected-vec3(0.,radius.y,0.)));
}
'''


style_switch = 'const bool gameStyle = ' + ('true' if release else 'false') + ';\n'
actor = context.program(vertex_shader='''#version 430
layout(std430, binding=0) readonly buffer Skinned { float vertex[]; };
uniform mat4 world, viewproj;
uniform float stroke;
in vec2 texcoord;
in uint index;
out vec2 uv;
out vec3 normal, position;
void main(){
    uint base=index*6;
    vec3 point=vec3(vertex[base],vertex[base+1],vertex[base+2]);
    vec3 axis=vec3(vertex[base+3],vertex[base+4],vertex[base+5]);
    normal=normalize(mat3(world)*axis);
    position=(world*vec4(point,1)).xyz;
    gl_Position=viewproj*vec4(position,1);
    vec2 edge=(viewproj*vec4(normal,0)).xy;
    gl_Position.xy+=edge*inversesqrt(dot(edge,edge)+0.04)*stroke*vec2(.00115,.00204)*gl_Position.w;
    gl_Position.z+=stroke*.00008;
    uv=texcoord;
}
''', fragment_shader='''#version 430
uniform sampler2D atlas;
uniform bool depthPass, toon;
uniform vec3 eye, tint, keyDirection;
uniform int kind;
uniform float opacity, stroke, beat;
in vec3 normal,position;
in vec2 uv;
out vec4 frag;
''' + shadow_sampling + '''

float cel(float threshold, float feather, float value){
    float width=feather+min(.065,.55*fwidth(value));
    return smoothstep(threshold-width,threshold+width,value);
}

''' + style_switch + (final_look.GAME if release else '') + '''
vec3 toonColor(vec3 base, vec3 axis, vec3 sight){
    float diffuse=dot(axis,keyDirection);
    bool skin=kind==1 || kind==2;
    float face=kind==2 ? 1. : 0.;
    float band=cel(skin ? -.13-.12*face : .04,skin ? .12+.06*face : .057,diffuse);
    float visibility=keyVisibility(position,.00039+.00046*(1.-abs(diffuse)),2.4+face*1.3);
    float lightSide=band*mix(visibility,1.,skin ? .19 : .0);
    float fill=clamp(.54+.46*dot(axis,normalize(vec3(.61,-.25,.45))),0.,1.);
    vec3 shadow=mix(vec3(.40,.43,.54),vec3(.69,.66,.70),skin ? 1. : 0.);
    vec3 lit=skin ? vec3(1.09,1.04,1.00) : vec3(1.14,1.09,1.03);
    vec3 light=mix(shadow+fill*vec3(.12,.13,.13),lit,lightSide);
    light*=mix(.94,1.,cel(.55,.13,diffuse));
    if(kind==3) return base*mix(vec3(.92,.91,.95),vec3(1.04,1.025,1.01),lightSide);
    if(kind==5) return base*vec3(1.07,1.035,1.01);
    vec3 color=base*light;
    vec3 back=normalize(vec3(.46,.78,.53));
    float rim=(1.-smoothstep(.05,.28,abs(dot(axis,sight))))*cel(.29,.19,dot(axis,back));
    color+=vec3(.38,.57,.76)*rim*(skin ? .032 : .078);
    float shine=dot(normalize(sight+keyDirection),axis);
    if(kind==4){
        float ribbon=1.-smoothstep(.06,.15,abs(axis.z-.48));
        color+=vec3(.080,.075,.082)*ribbon*cel(.67,.09,shine)*lightSide;
    }else if(kind==0){
        color+=vec3(.053,.047,.044)*cel(.93,.028,shine)*lightSide;
    }
    return color;
}

void main(){
    vec4 sampleColor = kind==5 ? vec4(tint,1.) : texture(atlas,uv);
    if(sampleColor.a<.46) discard;
    if(depthPass) return;
    if(stroke>0.){
        if(gameStyle){
            vec3 local=pow(max(sampleColor.rgb,vec3(0.)),vec3(2.2));
            frag=vec4(kind==1 || kind==2 ? vec3(.15,.053,.071) :
                vec3(.016,.008,.022)+local*vec3(.075,.046,.079),1.);
            return;
        }
        frag=toon ? vec4(kind==1 || kind==2 ? vec3(.045,.024,.034) : vec3(.018,.013,.027),1.)
                  : vec4(.009,.004,.021,1.);
        return;
    }
    vec3 base=pow(max(sampleColor.rgb,vec3(0.)),vec3(2.2));
    vec3 axis=normalize(normal), sight=normalize(eye-position);
''' + ('    if(toon){frag=vec4(gameColor(base,axis,sight),opacity);return;}\n' if release else '') + '''
    if(toon){frag=vec4(max(toonColor(base,axis,sight),vec3(0.)),opacity);return;}
    base=mix(vec3(dot(base,vec3(.25,.6,.15))),base,1.14);
    float diffuse=dot(axis,normalize(vec3(-.48,-.78,.54)));
    float front=abs(dot(axis,sight));
    vec3 light=mix(vec3(.43,.36,.64),vec3(.81,.77,.96),smoothstep(-.04,.015,diffuse));
    light=mix(light,vec3(1.15,1.09,1.04),smoothstep(.45,.51,diffuse));
    if(kind==1) light=mix(vec3(.89,.55,.61),vec3(1.13,1.025,1.),smoothstep(-.21,.03,diffuse));
    if(kind==2) light=mix(vec3(.98,.76,.78),vec3(1.14,1.07,1.03),smoothstep(-.36,.08,diffuse));
    if(kind==3 || kind==5) light=vec3(1.18,1.12,1.16);
    vec3 color=base*light;
    if(kind!=3 && kind!=5){
        vec3 projected=(sunlight*vec4(position,1.)).xyz*.5+.5;
        projected.z-=.00038+.00037*(1.-abs(diffuse));
        float shadow=1.-texture(shades,projected);
        vec3 shade=kind==2 ? vec3(.94,.72,.76) : kind==1 ? vec3(.83,.57,.64) : vec3(.55,.46,.71);
        color*=mix(vec3(1.),shade,shadow*smoothstep(-.08,.20,diffuse));
        float rim=1.-smoothstep(.19,.34,front);
        vec3 edge=mix(vec3(.22,.63,.98),vec3(1.,.22,.54),smoothstep(-.3,.3,axis.x));
        color+=rim*edge*(.34+.12*beat)*(kind==2?.22:1.)*(.65+.35*axis.z);
        vec3 halfway=normalize(sight+vec3(-.5,-.4,.8));
        float shine=dot(halfway,axis);
        if(kind==4){
            float ribbon=1.-smoothstep(.045,.09,abs(axis.z-.43+.065*sin(axis.x*14.)));
            color+=vec3(.28,.24,.27)*ribbon*smoothstep(.58,.83,shine);
            color+=vec3(.075,.056,.12)*smoothstep(.1,.8,axis.z);
        }else if(kind==0){
            color+=vec3(.12,.09,.16)*smoothstep(.946,.965,shine);
        }
    }
    frag=vec4(max(color,vec3(0.)),opacity);
}
''')


class Performer:
    def __init__(self, obj):
        self.obj = obj
        mesh = obj.data
        for modifier in obj.modifiers:
            if modifier.type == 'SOLIDIFY':
                modifier.show_viewport = False
        self.buffer = context.buffer(reserve=len(mesh.vertices)*24, dynamic=True)
        self.values = np.empty((len(mesh.vertices), 6), 'f')
        indices = array(mesh.loops, 'vertex_index', 1, 'i')
        uv = array(mesh.uv_layers['UVMap'].data, 'uv', 2)
        triangles = array(mesh.loop_triangles, 'loops', 3, 'i')
        slots = array(mesh.loop_triangles, 'material_index', 1, 'i').ravel()
        self.draws = []
        sequence = []
        offset = 0
        for slot in np.unique(slots):
            mat = mesh.materials[int(slot)]
            name = mat.name.split('.')[0]
            texture = mat.node_tree.nodes.get('mmd_base_tex')
            tex = image_texture(texture.image) if texture else None
            kind = 0
            if name in ('肌','肌上','肌下','肌2','脖','手'):
                kind = 1
            if name == '颜':
                kind = 2
            if name.startswith(('目','口','舌','睫','齿','眉','二重')):
                kind = 3
            if '发' in name and '饰' not in name:
                kind = 4
            if not tex:
                kind = 5
            elif release:
                kind = final_look.material(name, kind)
            group = triangles[slots == slot].ravel()
            sequence.append(group)
            if hasattr(mat, 'mmd_material'):
                alpha, diffuse = mat.mmd_material.alpha, mat.mmd_material.diffuse_color
            else:
                alpha, diffuse = material_values[mat.name]
            self.draws.append((kind, tex, offset, len(group), alpha,tuple(diffuse)[:3], '+' not in name))
            offset += len(group)
        self.vao = context.vertex_array(actor, [(context.buffer(uv), '2f', 'texcoord'),
                   (context.buffer(indices), '1u', 'index')], context.buffer(np.concatenate(sequence)))

    def update(self, graph):
        obj = self.obj.evaluated_get(graph)
        mesh = obj.data
        self.values[:, :3] = array(mesh.vertices, 'co', 3)
        self.values[:, 3:] = array(mesh.vertices, 'normal', 3)
        self.buffer.write(self.values)
        self.world = obj.matrix_world.copy()

    def draw(self, mirror, depth=False):
        if release:
            actor['headFront'].value = self.head_front
            actor['headUp'].value = self.head_up
        self.buffer.bind_to_storage_buffer(0)
        matrix(actor, 'world', self.world)
        for stroke in ([0] if mirror else [1, 0]):
            if stroke:
                context.enable(gl.CULL_FACE)
                context.cull_face = 'front'
            else:
                context.disable(gl.CULL_FACE)
            actor['stroke'].value = float(stroke)
            for kind, tex, offset, count, alpha, tint, ink in self.draws:
                if depth and (alpha<.46 or kind in (3,5,6,9,10)):
                    continue
                if stroke and (not ink or kind in (3,5,6,9,10)):
                    continue
                if toon and stroke:
                    actor['stroke'].value = .47 if kind in (1, 2) else .72
                    if release:
                        actor['stroke'].value = .56 if kind in (1,2) else .89
                if tex:
                    tex.use(0)
                actor['kind'].value = kind
                actor['opacity'].value = alpha
                actor['tint'].value = tint
                self.vao.render(vertices=count, first=offset)


stage = context.program(vertex_shader='''#version 430
uniform mat4 viewproj;
uniform float seconds;
in vec3 point, color;
in float style;
out vec3 rgb, position;
flat out int mode;
void main(){
    mode=int(style);
    position=point;
    rgb=color;
    if(mode==6){
        float phase=color.z;
        float radius=.025+.062*fract(phase*17.);
        position.x+=.22*sin(seconds*.97+phase*72.)+color.x*radius;
        position.z=mod(point.z-seconds*(.34+.4*phase),6.4)+color.y*radius*1.28;
    }
    gl_Position=viewproj*vec4(position,1.);
}
''', fragment_shader='''#version 430
uniform float seconds, beat, energy;
uniform vec3 dancers[3];
uniform bool toon;
in vec3 rgb,position;
flat in int mode;
out vec4 frag;
''' + shadow_sampling + style_switch + '''
void main(){
    vec3 color=rgb;
    float alpha=1.;
    if(mode==1){
        vec2 pixel=position.xz;
        vec2 grid=pixel*23.;
        float led=mix(1.-smoothstep(.23,.49,length(fract(grid)-.5)),.4,smoothstep(.45,1.1,length(fwidth(grid))));
        if(gameStyle) led=.39;
        float radius=length(pixel-vec2(0.,3.1));
        float wave=pow(.5+.5*cos(radius*4.7-seconds*2.8),10.);
        float chevron=smoothstep(.8,.99,cos(abs(pixel.x)*2.4+pixel.y*4.+seconds*2.));
        float gridlight=.24+.25*wave+.20*chevron;
        vec3 dye=mix(vec3(.58,.06,.46),vec3(.045,.55,.93),.5+.5*sin(pixel.x*.58+seconds*.64));
        color=vec3(.033,.011,.105)+vec3(.046,.008,.064)*exp(-abs(pixel.y-1.)*.45);
        color+=mix(.34,led,.60)*dye*gridlight*(.17+energy*.21+beat*.07);
        color+=vec3(.10,.012,.14)*exp(-abs(radius-2.6)*1.85);
    }else if(mode==2){
        float shade=1.;
        for(int idx=0;idx<3;idx++){
            vec2 dist=(position.xy-dancers[idx].xy)*vec2(1.6,3.2);
            shade*=1.-.72*exp(-dot(dist,dist));
        }
        vec2 tile=abs(fract(position.xy*.74)-.5);
        float seam=smoothstep(.494,.5,max(tile.x,tile.y));
        float radius=length(position.xy);
        float wash=.5+.5*cos(position.x*1.96+sin(seconds*.95)*position.y*.55);
        color=(vec3(.025,.009,.062)+vec3(.045,.014,.08)*wash+vec3(.013,.008,.02)*seam)*shade;
        color+=vec3(.06,.015,.04)*exp(-6.*abs(radius-3.05));
        alpha=1.-.235*shade;
        if(toon){
            float castShadow=1.-keyVisibility(position,.00052,7.0);
            color*=1.-.30*castShadow;
            alpha+=.08*castShadow;
        }
    }else if(mode==3){
        color*=1.35+1.45*beat+.38*sin(position.x*2.+seconds*4.);
    }else if(mode==4){
        color*=.75+.55*sin(seconds*2.9+position.x*49.+position.z*54.);
    }else if(mode==5){
        vec2 loc=position.xz;
        float height=loc.y-rgb.y;
        float slope=(.16+.17*sin(seconds*.86+rgb.z))*sign(rgb.x);
        float offset=abs(loc.x-rgb.x+slope*height);
        float reach=.08+.135*max(height,0.);
        float cone=(1.-smoothstep(.0,reach,offset)) * exp(-height*.48);
        float ray=exp(-offset*offset/(reach*reach*.28))*.22;
        color=mix(vec3(.19,.56,1.),vec3(1.,.16,.44),.5+.5*sin(rgb.z+seconds*.75));
        alpha=(cone+ray)*(.48+.23*beat+energy*.14)*smoothstep(0.,.23,height);
    }else if(mode==6){
        float phase=rgb.z;
        vec2 distance=abs(rgb.xy);
        float star=1.-smoothstep(.69,1.,sqrt(distance.x)+sqrt(distance.y));
        float flash=pow(.5+.5*cos(seconds*4.+phase*35.),3.);
        color=mix(vec3(.26,.89,1.),vec3(1.,.47,.72),step(.5,phase))*2.6;
        alpha=star*(.12+.9*flash)*smoothstep(.18,.68,position.z)*(1.-smoothstep(5.,6.2,position.z));
        alpha*=smoothstep(.41,.98,energy);
    }else if(mode==7){
        vec2 panel=position.yz;
        float section=floor(panel.x/1.5);
        float local=fract(panel.x/1.5);
        float trim=min(local,1.-local);
        float height=panel.y;
        vec3 accent=mix(vec3(.053,.64,.93),vec3(1.,.085,.44),mod(section,2.));
        color=vec3(.025,.012,.071)+.022*(1.+cos(height*6.+seconds));
        if(trim<.046) color=vec3(.013,.008,.03);
        if(trim>.05 && trim<.063) color=accent*.32;
        float row=floor(height*6.);
        float column=floor(local*8.);
        float level=6.+3.*sin(column*.7+section+seconds*3.)+beat*3.;
        if(column>0. && column<7. && row>=2. && row<level && fract(height*6.)<.65 && fract(local*8.)<.76)
            color=accent*(.22+.22*beat+.023*row);
        float angle=abs(local-.5)*1.2+height-seconds*.47;
        if(trim>.14 && height>2.2 && fract(angle)<.16) color=accent*.30;
        if(abs(height-.16)<.027 || abs(height-2.12)<.021) color=accent;
    }else{
        color*=.86+.11*energy+.11*beat;
    }
    if(toon){
        float luma=dot(color,vec3(.2126,.7152,.0722));
        color=mix(vec3(luma),color,.81);
        color*=mode==2 ? .61 : .76;
        if(mode==2) alpha=min(1.,alpha+.115);
        if(mode==5 || mode==6) alpha*=.64;
        if(gameStyle){
            color*=mode==2 ? .85 : .73;
            if(mode==2) alpha=min(1.,alpha+.04);
            if(mode==5) alpha*=.76;
        }
    }
    frag=vec4(color,alpha);
}
''')


def stage_vao(parts):
    return context.vertex_array(stage, [(context.buffer(np.vstack(parts).astype('f')), '3f 3f 1f', 'point','color','style')])


def environment():
    static, floor, lamps, audience, beams = [], [], [], [], []
    for obj in scene.objects:
        if obj.type != 'MESH' or obj.hide_render or obj.name.endswith('_mesh'):
            continue
        mesh = obj.data
        if not len(mesh.loop_triangles):
            continue
        coords = array(mesh.vertices, 'co', 3)
        faces = array(mesh.loop_triangles, 'vertices', 3, 'i').ravel()
        vertices = coords[faces]
        mat = mesh.materials[0]
        emission = next((item for item in mat.node_tree.nodes if item.type == 'EMISSION'), None)
        tint = tuple(emission.inputs[0].default_value)[:3] if emission else (.03,.02,.05)
        mode = 0
        group = static
        if obj.name.startswith('紫夜幕布'):
            mode = 1
        if obj.name.startswith('侧屏单元'):
            mode = 7
        if obj.name == '舞台地台':
            mode, group = 2, floor
        if obj.name.startswith('灯芯'):
            mode = 3
        if obj.name.startswith('星点'):
            mode = 4
        if obj.name.startswith('观众'):
            group = audience
        if obj.name.startswith(('荧光棒', '灯芯')):
            lamps.append((obj, vertices, tint, mode))
            continue
        world = np.asarray(obj.matrix_world)
        xyz = vertices @ world[:3,:3].T + world[:3,3]
        if release and mode == 1 and '--trim-curtain' in args:
            xyz[:,2] = np.maximum(xyz[:,2],0.)
        if release:
            final_look.stabilize(obj.name, xyz)
        group.append(np.column_stack((xyz, np.tile((*tint,mode), (len(xyz),1)))))
    sources = sorted(tuple(obj.matrix_world.translation) for obj, _, _, mode in lamps
                     if mode==3 and obj.location.z<3 and abs(obj.location.x)>.1)
    for index, (lateral, depth, base) in enumerate(sources):
        corners = [(lateral+side,depth-.05,level,lateral,base,index*1.12,5) for side,level in
                   [(-.18,base),(.18,base),(3.8,7.3),(-.18,base),(3.8,7.3),(-3.8,7.3)]]
        beams.extend(corners)
    rng = np.random.default_rng(610)
    for index in range(154):
        lateral, depth, altitude = rng.uniform((-5.3,1.42,0),(5.3,3.55,6.4))
        phase = rng.random()
        beams.extend((lateral,depth,altitude,side,level,phase,6)
                     for side,level in [(-1,-1),(1,-1),(1,1),(-1,-1),(1,1),(-1,1)])
    dynamic = np.empty((sum(len(part[1]) for part in lamps),7),'f')
    buffer = context.buffer(dynamic, dynamic=True)
    vao = context.vertex_array(stage, [(buffer,'3f 3f 1f','point','color','style')])

    def update(eye):
        offset = 0
        for obj, vertices, color, mode in lamps:
            if toon and mode == 0 and (obj.matrix_world.translation-eye).length < 1.15:
                continue
            transform = np.asarray(obj.matrix_world)
            segment = dynamic[offset:offset+len(vertices)]
            segment[:,:3] = vertices @ transform[:3,:3].T + transform[:3,3]
            segment[:,3:] = (*color,mode)
            offset += len(vertices)
        buffer.write(dynamic)
        return offset

    return stage_vao(static), stage_vao(floor), stage_vao(audience), stage_vao(beams), vao, update


fullscreen = '''#version 430
out vec2 uv;
void main(){
    uv=vec2((gl_VertexID<<1)&2, gl_VertexID&2);
    gl_Position=vec4(uv*2.-1.,0.,1.);
}
'''
blur = context.program(vertex_shader=fullscreen, fragment_shader='''#version 430
uniform sampler2D image;
uniform vec2 direction;
uniform float threshold;
in vec2 uv;
out vec4 frag;
vec3 lookup(float distance){
    vec3 value=texture(image,uv+direction*distance).rgb;
    return max(value-threshold,vec3(0.));
}
void main(){
    vec3 glow=.227027*lookup(0.)+.316216*(lookup(1.385)+lookup(-1.385))+.07027*(lookup(3.23)+lookup(-3.23));
    frag=vec4(glow,1.);
}
''')
grade = context.program(vertex_shader=fullscreen,fragment_shader='''#version 430
uniform sampler2D image, bloom, broad;
uniform float fade;
in vec2 uv;
out vec4 frag;
uniform bool concertGrade, toon;
void main(){
    vec3 color=texture(image,uv).rgb;
    if(toon){
        color+=texture(bloom,uv).rgb*.15+texture(broad,uv).rgb*.10;
        float peak=max(color.r,max(color.g,color.b));
        float excess=max(peak-.74,0.);
        float scale=(.74+.26*(1.-exp(-excess/.26)))/max(peak,.74);
        color*=scale*(1.-.22*dot(uv-.5,uv-.5));
        frag=vec4(pow(max(color,vec3(0.)),vec3(.46))*fade,1.);
        return;
    }
    if(concertGrade){
        color+=texture(bloom,uv).rgb*.25+texture(broad,uv).rgb*.24;
        float luma=dot(color,vec3(.2126,.7152,.0722));
        color=mix(vec3(luma),color,1.055);
        color*=mix(vec3(.85,.87,.94),vec3(1.04,1.02,1.),smoothstep(.025,.46,luma));
    }else{
        color+=texture(bloom,uv).rgb*.37+texture(broad,uv).rgb*.49;
    }
    color=mix(color,vec3(.86)+.14*(1.-exp(-max(color-.86,vec3(0.))*5.)),smoothstep(.77,1.,color));
    color*=1.04-.52*dot(uv-.5,uv-.5);
    color=pow(max(color,vec3(0.)),vec3(.46));
    frag=vec4(color*fade,1.);
}
''')
grade['bloom'].value=1
grade['concertGrade'].value=scene.get('dance_version') in (11, 12, 13, 14, 15, 16)
for shader in (actor, stage, grade):
    shader['toon'].value = toon
grade['broad'].value=2
blur_quad = context.vertex_array(blur, [])
grade_quad = context.vertex_array(grade, [])
size = width, height
samples = 4
surface = context.framebuffer(context.renderbuffer(size,4,samples=samples,dtype='f2'),context.depth_renderbuffer(size,samples=samples))
resolved = context.framebuffer(context.texture(size,4,dtype='f2'))
buffers = [context.framebuffer(context.texture((width//scale,height//scale),4,dtype='f2')) for scale in (4,4,12,12)]
for buffer in [resolved,*buffers]:
    buffer.color_attachments[0].repeat_x = buffer.color_attachments[0].repeat_y = False
final = context.framebuffer(context.renderbuffer(output_size,4))
if release:
    defocus = context.program(vertex_shader=fullscreen,fragment_shader=final_look.DEFOCUS)
    backdrop_quad = context.vertex_array(defocus, [])
cast = [Performer(obj) for obj in scene.objects if obj.name.endswith('_mesh')]
backdrop, platform, fans, shafts, lights, animate = environment()
flip = Matrix.Diagonal((1,1,-1,1))
light_axis = Vector((-.43,-.81,.57) if toon else (-.48,-.78,.54)).normalized()
actor['keyDirection'].value = tuple(light_axis)
light_side = Vector((0,0,1)).cross(light_axis).normalized()
light_up = light_axis.cross(light_side)
sunlight = Matrix((light_side/3.1,light_up/3.1,-light_axis/4.)).to_4x4() @ Matrix.Translation((0,0,-1))
shadow_texture = context.depth_texture((3072,3072))
shadow_texture.compare_func = '<='
shadow_texture.repeat_x = shadow_texture.repeat_y = False
shadow_buffer = context.framebuffer(depth_attachment=shadow_texture)
for shader in (actor, stage):
    matrix(shader,'sunlight',sunlight)
    shader['shades'].value = 3
cuts = sorted([(marker.frame,marker.camera) for marker in scene.timeline_markers if marker.camera],key=lambda entry: entry[0])


def render(frame, camera_id=None):
    scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    cam = next((obj for start,obj in reversed(cuts) if start<=frame),scene.camera)
    if camera_id:
        cam = next(obj for obj in scene.objects if obj.name.startswith('镜头 '+camera_id))
    if '--movie' not in args:
        print('Camera',frame,cam.name,flush=True)
    if release:
        cam.data.clip_start = .28
        cam.data.clip_end = 80.
    projection = cam.calc_matrix_camera(graph, x=width, y=height) @ cam.matrix_world.inverted()
    eye = cam.matrix_world.translation
    if portrait is not None:
        index = frame-int(portrait['start'])
        if not 0 <= index < len(portrait['eye']):
            raise ValueError(frame)
        projection = Matrix(portrait['projection'][index].tolist())
        eye = Vector(portrait['eye'][index])
    for item in cast:
        item.update(graph)
        if release:
            final_look.update_head(item, graph)
    light_vertices = animate(eye)
    seconds = (frame-1)/fps
    steady = native or scene.get('dance_version',0)>=5
    beat = 0. if steady else np.exp(-4*((seconds-.06)*2.6 % 1))
    stage['seconds'].value = 0. if steady else seconds
    stage['beat'].value = actor['beat'].value = beat
    stage['energy'].value = .4 if steady else np.interp(seconds,[110.5,111.3,122.7,123.8,129.,129.7,184.4,186.],[.4,1.,1.,.4,.4,1.,1.,.4])
    if not native and scene.get('dance_version',0)>=8:
        stage['seconds'].value = seconds*.32
        stage['beat'].value = .085*(1+np.cos((seconds-.06)*np.pi*2.6))
        stage['energy'].value = np.interp(seconds,[0,12,35,43,79,97,109,111,123,129,132,181,186],[.3,.52,.52,.4,.57,.44,.51,.94,.8,.48,.98,.93,.35])
    stage['dancers'].value = [tuple(item.world.translation) for item in cast]
    actor['eye'].value = tuple(eye)
    shadow_buffer.use()
    shadow_buffer.clear(depth=1)
    context.enable_only(gl.DEPTH_TEST)
    matrix(actor,'viewproj',sunlight)
    actor['depthPass'].value = True
    resolved.color_attachments[0].use(3)
    for item in cast:
        item.draw(True,True)
    actor['depthPass'].value = False
    shadow_texture.use(3)
    surface.use()
    surface.clear(.014,.005,.05,1,depth=1)
    context.enable_only(gl.DEPTH_TEST | gl.BLEND)
    for mirror in [True,False]:
        view = projection @ flip if mirror else projection
        for shader in [stage,actor]:
            matrix(shader,'viewproj',view)
        if not mirror:
            platform.render()
        backdrop.render()
        lights.render(vertices=light_vertices)
        if not mirror:
            fans.render()
            surface.depth_mask = False
            context.blend_func = gl.SRC_ALPHA, gl.ONE
            shafts.render()
            context.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
            surface.depth_mask = True
            if release:
                context.disable(gl.DEPTH_TEST | gl.BLEND)
                context.copy_framebuffer(resolved,surface)
                surface.use()
                resolved.color_attachments[0].use(0)
                distance = min((item._cloth_v3.arm.matrix_world @ item._cloth_v3.arm.evaluated_get(graph).pose.bones['頭'].head-eye).length for item in cast)
                detail = min(1., max(0., (cam.data.lens / max(distance,.4)-9.)/10.))
                defocus['radius'].value = (.83+detail*.88)*width/1920
                backdrop_quad.render(vertices=3)
                context.enable(gl.DEPTH_TEST | gl.BLEND)
        for item in cast:
            item.draw(mirror)
    context.disable(gl.DEPTH_TEST | gl.BLEND)
    context.copy_framebuffer(resolved,surface)
    if size != output_size:
        resolved.color_attachments[0].build_mipmaps(max_level=1)
    source = resolved
    for index, output in enumerate(buffers):
        output.use()
        source.color_attachments[0].use(0)
        blur['direction'].value = (0,1.45/output.height) if index%2 else (1.45/output.width,0)
        blur['threshold'].value = (.76 if toon else .68) if not index else 0
        blur_quad.render(vertices=3)
        source = output
    final.use()
    for unit, buffer in enumerate([resolved,buffers[1],buffers[3]]):
        buffer.color_attachments[0].use(unit)
    grade['fade'].value = 1. if native else min(1., frame*30/(fps*35), (scene.frame_end+1-frame)*30/(fps*52))
    grade_quad.render(vertices=3)
    return final.read(components=4)


if __name__ == '__main__':
    output = folder / ('渲染检查_60' if fps==60 else '渲染检查')
    if not native and scene.get('dance_version') in range(3,18):
        sys.path.insert(0,str(tools))
        if scene['dance_version'] == 17:
            import cloth_v17 as cloth
            output = folder / '渲染检查_第十七版'
        elif scene['dance_version'] == 16:
            import cloth_v16 as cloth
            output = folder / '渲染检查_第十六版'
        elif scene['dance_version'] == 15:
            import cloth_v15 as cloth
            output = folder / '渲染检查_第十五版'
        elif scene['dance_version'] in (11, 12, 13, 14):
            import cloth_v11 as cloth
            edition = {11:'第十一版', 12:'第十二版', 13:'第十三版', 14:'第十四版'}[scene['dance_version']]
            output = folder / f'渲染检查_{edition}'
        else:
            import cloth_v3 as cloth
            output = folder / ('渲染检查_第'+'三四五六七八九十'[scene['dance_version']-3]+'版')
        cloth.install(sys.modules[__name__])
    if native:
        output = Path(bpy.data.filepath).parent / '渲染检查'
        if draft:
            from types import SimpleNamespace
            for item in cast:
                item._cloth_v3 = SimpleNamespace(arm=item.obj.find_armature())
        elif 'native_physics_start' in scene:
            sys.path.insert(0, str(tools))
            if '--drape-trial' in args:
                import drape_trial as native_cloth
            elif '--soft-trial' in args:
                import soft_trial as native_cloth
            else:
                import native_cloth
            native_cloth.install(sys.modules[__name__])
    elif toon:
        output = folder / '渲染检查_第十七版_三渲二'
    if '--fixed' in args:
        output = output / '固定机位'
    if '--clip-dir' in args:
        output = Path(args[args.index('--clip-dir')+1])
    output.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    if '--movie' in args or '--review-ranges' in args:
        if '--review-ranges' in args:
            spans = [tuple(map(int, part.split('-'))) for part in args[args.index('--review-ranges')+1].split(',')]
            if not native or any(not 1 <= first <= last <= scene.frame_end for first, last in spans):
                raise ValueError('Invalid native review range')
            frames = [frame for first, last in spans for frame in range(first, last+1)]
            start, stop = frames[0], frames[-1]
        else:
            start, stop = map(int,args[args.index('--movie')+1:args.index('--movie')+3])
            frames = range(start,stop+1)
        if native and not 1 <= start <= stop <= scene.frame_end:
            raise ValueError(f'Expected movie range within 1..{scene.frame_end}')
        target = output / f'part_{start:04d}_{stop:04d}.mp4'
        if draft:
            frames = frames[::4]
            target = output / f'preview_{start:04d}_{stop:04d}.mp4'
        if '--review-ranges' in args:
            target = output / '修正复查.mp4'
        audit_file = None
        if '--audit' in args:
            import csv
            from native_cloth_check import Probe
            if not native or 'native_physics_start' not in scene or len(cast) != 3:
                raise ValueError('Expected three baked native rigs')
            probes = [Probe(item.obj) for item in cast]
            for probe, item in zip(probes, cast):
                probe.solver = item._cloth_v3
            audit_file = target.with_suffix('.csv').open('w', encoding='utf-8-sig', newline='')
            audit_writer = None
        with NamedTemporaryFile(dir=output, prefix=f'.{target.stem}_', suffix='.mp4', delete=False) as temp:
            pending = Path(temp.name)
        try:
            codec = (['-c:v','libx264','-preset','fast','-crf','13','-threads','3'] if '--cpu-encode' in args else
                     ['-c:v','h264_nvenc','-preset','p5','-tune','hq','-rc','vbr','-cq','13' if release else '16','-b:v','0'])
            with subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-s',f'{output_size[0]}x{output_size[1]}',
                        '-pix_fmt','rgba','-r',str(fps/4 if draft else fps),'-i','-','-vf','vflip,scale=out_color_matrix=bt709,format=yuv420p',
                        *codec,
                        '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',str(pending)],
                        stdin=subprocess.PIPE) as process:
                for frame in frames:
                    process.stdin.write(render(frame))
                    if audit_file:
                        for probe, item in zip(probes, cast):
                            if not np.isfinite(item.values).all():
                                raise ValueError((frame, item.obj.name))
                            row = dict(frame=frame, actor=item.obj.name, **probe.measure(item.values[:, :3]))
                            if audit_writer is None:
                                audit_writer = csv.DictWriter(audit_file, fieldnames=row)
                                audit_writer.writeheader()
                            audit_writer.writerow(row)
                    if (frame-start)%60 == 0:
                        if audit_file:
                            audit_file.flush()
                        print('Rendered',frame,'elapsed',round(time.monotonic()-started,2),flush=True)
                process.stdin.close()
                if process.wait():
                    raise RuntimeError('FFmpeg failed')
            pending.replace(target)
        finally:
            if audit_file:
                audit_file.close()
            pending.unlink(missing_ok=True)
    else:
        samples = [int(value) for value in args if value.isdigit()] or [400]
        for frame in samples:
            for camera_id in ('ABCD' if '--cameras' in args else [None]):
                result = Image.frombytes('RGBA',output_size,render(frame,camera_id),'raw','RGBA',0,-1)
                result.convert('RGB').save(output / f'检查_{frame:04d}{camera_id or ""}.png')
    print('Elapsed',time.monotonic()-started,flush=True)
