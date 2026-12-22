"""OpenGL 3.3 periodic material MRT and wrapped Scharr normal pass."""

from contextlib import ExitStack

import moderngl
from PIL import Image

from . import TextureSet
from .materials import PATTERNS

VERTEX = """#version 330
void main(){
    vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
    gl_Position=vec4(p,0.,1.);
}
"""

SURFACE = (
    "#version 330\n"
    + "".join(f"#define {name.upper()} {i}\n" for i, name in enumerate(PATTERNS))
    + """
layout(location=0) out vec4 base;
layout(location=1) out vec3 orm;
layout(location=2) out vec3 emission;
layout(location=3) out float height;
uniform int pattern,seed,period;
uniform float wear,wet,rough,metal,alpha;
uniform vec2 grid;
uniform vec3 tint;
uniform bool mask;
const float TAU=6.28318530718;

float hash(vec2 cell){
    uint h=uint(cell.x)*1597334677u ^ uint(cell.y)*3812015801u ^ uint(seed);
    h=(h^(h>>16u))*2246822519u;
    return float(h^(h>>13u))/4294967296.;
}
float noise2(vec2 uv,vec2 freq){
    vec2 p=uv*freq;
    vec2 a=mod(floor(p),freq),b=mod(a+1.,freq),f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(a),hash(vec2(b.x,a.y)),f.x),
               mix(hash(vec2(a.x,b.y)),hash(b),f.x),f.y);
}
float edge(float coord){
    return abs(fract(coord+.5)-.5);
}
void main(){
    vec2 uv=vec2(ivec2(gl_FragCoord.xy)%period)/float(period);
    float macro=noise2(uv,vec2(4,3));
    float grain=noise2(uv,vec2(42,33))-.5;
    float fine=hash(floor(uv*float(period)+.5))-.5;
    float streak=noise2(uv,vec2(87,3));
    float micro=.44*grain+.56*fine;
    float r=rough,m=metal,a=alpha,face=1.,detail=1.;
    vec3 rgb=tint;
    float h=.6*micro;
    vec2 p=uv*grid;
    float line=edge(p.x);
    if(pattern==BOND || pattern==FLEMISH || pattern==FORMED || pattern==TILE ||
       pattern==WOOD || pattern==CHAR || pattern==CHEVRON){
        if(pattern==CHEVRON) p.y+=4.*abs(fract(p.x*.5)-.5);
        if(pattern==BOND || pattern==WOOD || pattern==FLEMISH) p.x+=.5*mod(floor(p.y),2.);
        float dist=min(edge(p.x)/grid.x,edge(p.y)/grid.y);
        if(pattern==FLEMISH) dist=min(dist,edge(p.x-.667)/grid.x);
        face=smoothstep(.0018,.0048,dist+wear*.0012*grain);
        float tile=hash(mod(floor(p),grid))-.5;
        detail+=.23*tile;
        h=.92*face+.12*micro;
        if(pattern==FORMED){
            vec2 tie=(abs(fract(p)-.5)-.37)/grid;
            float pit=1.-smoothstep(.004,.009,length(tie));
            face*=1.-pit;
            h-=.8*pit;
        }
        if(pattern==WOOD || pattern==CHEVRON || pattern==CHAR){
            vec2 wood=(pattern==CHAR?uv.yx:vec2(uv.x,p.y/grid.y));
            float fiber=noise2(wood+macro*.018,vec2(15,250))-.5;
            detail+=fiber*.4;
            h+=fiber*.28;
            rgb*=.5+.5*face;
        }else{
            rgb=mix(pattern==FORMED?tint*.65:vec3(.68,.64,.565),rgb,face);
            r=mix(.89,r,face);
        }
    }else if(pattern==FLUTE){
        h=pow(max(0.,.5-.5*cos(TAU*p.x)),.45);
        detail=.84+.18*h;
    }else if(pattern==SIDING || pattern==BARREL){
        h=fract(p.y)*.48;
        h+=pattern==BARREL?.52*sin(3.14159265*fract(p.x)):.08*grain;
        detail=.88+.2*h;
        face=smoothstep(.0,.04,fract(p.y));
    }else if(pattern==SEAM || pattern==COPPER){
        h=1.-smoothstep(.01,.045,line)+.04*grain;
        if(pattern==COPPER){
            float rust=smoothstep(.34,.72,.65*macro+.35*streak+.3*grain);
            rgb=mix(rgb,vec3(.25,.57,.51),rust);
            m=mix(m,.15,rust); r=mix(r,.74,rust);
        }
    }else if(pattern==ROAD){
        detail=.91+.25*micro+.07*cos(TAU*p.x);
        float fissure=1.-smoothstep(.002,.009,abs(macro+.11*grain-.48));
        detail-=.19*fissure; h-=.4*fissure;
    }else if(pattern==CHIPS){
        float chip=noise2(uv,vec2(108));
        detail+=chip>.74?-.37:(chip<.25?.15:0.);
        float divider=1.-smoothstep(.003,.006,min(line,edge(p.y)));
        m=.9*divider;
        rgb=mix(rgb,vec3(.72,.52,.22),divider);
    }else if(pattern==BRUSH || pattern==STONE || pattern==STUCCO){
        h=noise2(uv,grid)-.5+.18*micro;
        detail+=h*(pattern==STONE?.28:.12);
    }else if(pattern==MARBLE){
        float vein=edge(p.x+p.y+1.45*macro+.14*grain+.012*fine);
        detail-=.43*exp(-vein*29.)+.1*macro;
        h=.12*grain-.25*exp(-vein*70.);
    }else if(pattern==WEAVE){
        h=sin(TAU*p.x)*sin(TAU*p.y)*.5;
        detail+=h*.2+.1*cos((p.x+p.y)*TAU/8.);
    }else if(pattern==LEADED){
        float came=min(edge(p.x+p.y),edge(p.x-p.y));
        face=smoothstep(.025,.065,came);
        rgb=mix(vec3(.25),.49+.34*cos(vec3(0.,2.,4.)+TAU*floor(p.x+p.y)*.25),face);
        h=1.-face; m=.85*h; r=.10+.35*h; a=mix(1.,a,face);
    }else if(pattern==DICHROIC){
        rgb=.57+.27*cos(vec3(0.,2.,4.)+TAU*(uv.x+macro));
        h=macro;
    }else if(pattern==WATER){
        h=sin(TAU*(p.x+macro))*.26+sin(TAU*(p.y+macro+.22*grain))*.26;
        detail+=.72*exp(-abs(h)*47.);
    }else if(pattern==GLASS) h=macro;
    float dirt=wear*(1.-smoothstep(.0,.2,edge(uv.y)))*(.13+.22*streak);
    float rain=wear*smoothstep(.58,.9,streak)*smoothstep(.03,.22,uv.y)*(1.-smoothstep(.4,.97,uv.y));
    float ao=.76+.24*face;
    float pond=wet*smoothstep(.25,.65,macro+.15*grain);
    detail*=1.+wear*(macro-.5)*.2+.085*micro-dirt-.21*rain;
    detail*=mix(1.,ao,.22)*(1.-.42*pond);
    if(mask){rgb=vec3(mix(.64,.785,face)); a=face;}
    base=vec4(clamp(rgb*detail,32./255.,235./255.),a);
    height=h*(1.-.95*pond);
    r+=min(.14,r*.48)*micro+.11*dirt+.07*rain;
    orm=vec3(ao,mix(clamp(r,.04,.98),.065,pond),m);
    emission=pattern==LEADED?base.rgb*.18*face:vec3(0.);
}
"""
)

NORMAL = """#version 330
uniform sampler2D field;
uniform int period;
uniform float gain;
out vec3 normal;
float h(int x,int y){
    ivec2 p=ivec2(gl_FragCoord.xy)+ivec2(x,y);
    return texelFetch(field,(p+period)%period,0).r;
}
void main(){
    float x=3.*(h(-1,-1)-h(1,-1)+h(-1,1)-h(1,1))+10.*(h(-1,0)-h(1,0));
    float y=3.*(h(-1,1)-h(-1,-1)+h(1,1)-h(1,-1))+10.*(h(0,1)-h(0,-1));
    normal=normalize(vec3(vec2(x,y)*gain,1.))*.5+.5;
}
"""


def _draw(ctx, mat, n, rgb, seed, weathering, wetness, tint_mask):
    if not hasattr(ctx, "_forge_baker"):
        passes = []
        for source in (SURFACE, NORMAL):
            program = ctx.program(vertex_shader=VERTEX, fragment_shader=source)
            passes.append((program, ctx.vertex_array(program, [])))
        ctx._forge_baker = passes
    (surface, quad), (normal, gradient) = ctx._forge_baker
    for key, value in {
        "pattern": PATTERNS.index(mat.pattern),
        "seed": seed,
        "period": n - 1,
        "wear": weathering,
        "wet": wetness,
        "rough": mat.roughness,
        "metal": mat.metalness,
        "alpha": mat.alpha,
        "grid": mat.grid,
        "tint": rgb,
        "mask": tint_mask,
    }.items():
        surface[key].value = value
    normal["period"].value = n - 1
    normal["gain"].value = mat.relief * (n - 1) / (32 * mat.tile)
    normal["field"].value = 15
    with ExitStack() as stack:

        def keep(obj):
            stack.callback(obj.release)
            return obj

        size = (n, n)
        # RGBA8 avoids the driver's expensive RGB row repacking on readback.
        color, orm, emission, bump = [keep(ctx.texture(size, 4)) for _ in range(4)]
        height = keep(ctx.texture(size, 1, dtype="f2"))
        target = keep(ctx.framebuffer([color, orm, emission, height]))
        output = keep(ctx.framebuffer([bump]))
        with keep(ctx.scope(framebuffer=target, enable_only=0)):
            quad.render(vertices=3)
        with keep(ctx.scope(framebuffer=output, enable_only=0)):
            height.use(location=15)
            gradient.render(vertices=3)

        def read_rgb(tex):
            return Image.frombytes("RGB", size, tex.read(), "raw", "RGBX")

        return TextureSet(
            Image.frombuffer("RGBA", size, color.read(), "raw", "RGBA", 0, 1),
            read_rgb(bump),
            read_rgb(orm),
            read_rgb(emission) if mat.pattern == "leaded" else Image.new("RGB", size),
        )


def render(*args, ctx=None, required=False):
    owned = ctx is None
    if owned:
        try:
            ctx = moderngl.create_context(standalone=True, require=330)
        except Exception:
            if required:
                raise
            return None
    try:
        return _draw(ctx, *args)
    except moderngl.Error:
        if required:
            raise
        return None
    finally:
        if owned:
            ctx.release()
