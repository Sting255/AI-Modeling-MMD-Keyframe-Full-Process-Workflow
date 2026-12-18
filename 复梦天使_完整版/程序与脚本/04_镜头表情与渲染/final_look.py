from mathutils import Vector


def material(name, kind):
    if name in ('目', '目光', '目光2'):
        return 6
    if name in ('发饰', '衣饰', '裙饰', '耳饰', '腿环', '头饰', '角'):
        return 7
    if name in ('鞋', '鞋2', '裤'):
        return 8
    if name == '齿':
        return 9
    if name in ('口', '舌'):
        return 10
    return kind


def stabilize(name, xyz):
    if name.startswith(('阶台 · ', '徽章 · ', '灯具 · ')):
        suffix = name.split(' · ')[-1]
        offsets = {'暗钢': .00065, '桁架黑': .00025, '切面': .0001, '釉青': -.0002,
                   '梅红': -.00035, '舞台洋红': -.00045, '薄荷青': -.00055,
                   '樱': -.0006, '兰紫': -.0007, '舞台玫粉': -.00075, '晨星内芯': -.00085}
        xyz[:, 1] += offsets.get(suffix, 0.)


def update_head(item, graph):
    arm = item._cloth_v3.arm.evaluated_get(graph)
    bone = arm.pose.bones['頭']
    transform = arm.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted()
    axes = transform.to_3x3().normalized()
    item.head_up = tuple(axes @ Vector((0, 0, 1)))
    item.head_front = tuple(axes @ Vector((0, -1, 0)))


GAME = '''
uniform vec3 headUp, headFront;
vec3 gameColor(vec3 base, vec3 axis, vec3 sight){
    float facing=clamp(dot(axis,sight),0.,1.);
    float diffuse=dot(axis,keyDirection);
    float visible=keyVisibility(position,.00052+.00037*(1.-abs(diffuse)),3.);
    float direct=cel(.02,.065,diffuse)*visible;
    float mid=cel(-.42,.09,diffuse)*(.57+.43*visible);
    float bright=cel(.62,.1,diffuse);
    float lum=dot(base,vec3(.2126,.7152,.0722));
    base=max(vec3(0.),mix(vec3(lum),base,1.085));
    if(kind==6) return base*vec3(1.25,1.20,1.26)+.035*cel(.4,.12,lum);
    if(kind==9) return base*vec3(.92,.84,.87);
    if(kind==10) return base*vec3(1.12,.84,.89);
    if(kind==3) return base*vec3(1.055,1.02,1.09);
    if(kind==5) return base*1.08;
    float fresnel=1.-smoothstep(.055,.36,facing);
    float side=dot(axis,normalize(vec3(-.82,.2,.54)));
    vec3 edge=mix(vec3(.97,.29,.49),vec3(.30,.75,1.),smoothstep(-.3,.3,side));
    float edgeLight=fresnel*cel(.26,.14,axis.z*.75+abs(axis.x)*.54);
    if(kind==2){
        vec3 localKey=normalize(headFront*.88+headUp*.24+keyDirection*.34);
        float mask=cel(.0,.21,dot(axis,localKey));
        float fringe=.8+.2*smoothstep(.1,.9,visible);
        vec3 tone=mix(vec3(.90,.62,.69),vec3(1.23,1.13,1.14),mask*fringe);
        return base*tone+vec3(.021,.010,.014)+edge*.036*edgeLight;
    }
    if(kind==1){
        vec3 tone=mix(vec3(.75,.48,.57),vec3(1.03,.79,.83),mid);
        tone=mix(tone,vec3(1.19,1.09,1.10),direct);
        return base*tone+vec3(.012,.005,.009)+edge*.062*edgeLight;
    }
    vec3 shade=mix(vec3(.38,.36,.56),vec3(.73,.70,.86),mid);
    shade=mix(shade,vec3(1.21,1.16,1.24),direct);
    vec3 color=base*shade;
    float gloss=dot(normalize(sight+keyDirection),axis);
    if(kind==4){
        float across=dot(axis,headUp);
        float ribbon=1.-smoothstep(.035,.115,abs(across-.39-.06*dot(axis,headFront)));
        float hairKey=cel(.30,.08,gloss)*(.55+.45*visible);
        color=mix(color,base*vec3(1.12,1.03,1.17),.26);
        color+=ribbon*hairKey*vec3(.135,.119,.155);
        color+=edge*edgeLight*.19;
    }else if(kind==7){
        color+=vec3(.46,.37,.29)*cel(.89,.033,gloss)*visible;
        color+=vec3(.07,.085,.135)*cel(.48,.07,-axis.z)+edge*edgeLight*.21;
    }else if(kind==8){
        color+=vec3(.105,.098,.136)*cel(.83,.065,gloss)*visible+edge*edgeLight*.14;
    }else{
        color*=.98+.08*bright;
        color+=vec3(.035,.031,.05)*cel(.92,.08,gloss)*visible+edge*edgeLight*.095;
    }
    return color+vec3(.006,.004,.01);
}
'''


DEFOCUS = '''
#version 430
uniform sampler2D image;
uniform float radius;
in vec2 uv;
out vec4 frag;
void main(){
    vec2 stepSize=vec2(radius)/textureSize(image,0);
    vec3 color=texture(image,uv).rgb*4.;
    color+=texture(image,uv+stepSize*vec2(-1.,-1.)).rgb;
    color+=texture(image,uv+stepSize*vec2(1.,1.)).rgb;
    color+=texture(image,uv+stepSize*vec2(-1.,1.)).rgb;
    color+=texture(image,uv+stepSize*vec2(1.,-1.)).rgb;
    color+=2.*texture(image,uv+stepSize*vec2(0.,1.)).rgb;
    color+=2.*texture(image,uv-stepSize*vec2(0.,1.)).rgb;
    color+=2.*texture(image,uv+stepSize*vec2(1.,0.)).rgb;
    color+=2.*texture(image,uv-stepSize*vec2(1.,0.)).rgb;
    frag=vec4(color/16.,1.);
}
'''
