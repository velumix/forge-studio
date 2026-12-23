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
uniform bool mask,sheltered;
const float TAU=6.28318530718;

float hash(vec2 cell){
    uint h=uint(cell.x)*1597334677u ^ uint(cell.y)*3812015801u ^ uint(seed);
    h=(h^(h>>16u))*2246822519u;
    return float(h^(h>>13u))/4294967296.;
}
float noise2(vec2 uv,vec2 freq){
    vec2 p=uv*freq;
    // Center integer cells before dividing. A rounded-down reciprocal in
    // mod(7.,7.) can otherwise sample column 7 instead of wrapping to 0.
    vec2 cell=floor(p);
    vec2 a=cell-floor((cell+.5)/freq)*freq;
    vec2 b=a+1.-step(freq,a+1.)*freq,f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(a),hash(vec2(b.x,a.y)),f.x),
               mix(hash(vec2(a.x,b.y)),hash(b),f.x),f.y);
}
float edge(float coord){
    return abs(fract(coord+.5)-.5);
}
float aggregate(vec2 uv,float grain,float fine,out float chip){
    vec2 cell=floor(uv*38.);
    float shade=hash(cell),angle=TAU*hash(cell.yx),aux=hash(cell+vec2(7,11));
    vec2 xy=fract(uv*38.)-.5+.35*(vec2(aux,shade)-.5);
    float c=cos(angle),s=sin(angle);
    vec2 ab=mat2(c,s,-s,c)*xy;
    float dist=max(abs(ab.x)+.36*ab.y,abs(ab.y*1.4)-.4*ab.x);
    dist+=.06*grain+.03*fine-.19*aux;
    chip=1.-smoothstep(.09,.16,dist);
    float grit=noise2(uv,vec2(116));
    float detail=1.-.36*smoothstep(.71,.83,grit)+.16*(1.-smoothstep(.14,.26,grit));
    return detail+chip*(.77*shade-.54);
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
    float h=.6*micro,divider=0.;
    vec2 p=uv*grid;
    float line=edge(p.x);
    if(pattern==WOOD || pattern==CHAR || pattern==CHEVRON || pattern==VENEER){
        vec2 st=uv.yx;
        float board=0.;
        if(pattern!=VENEER){
            if(pattern==CHEVRON) p.y+=2.*grid.y/grid.x*abs(fract(p.x*.5)-.5);
            if(pattern==WOOD) p.x+=.5*mod(floor(p.y),2.);
            float dist=min(edge(p.x)/grid.x,edge(p.y)/grid.y);
            face=smoothstep(.0007,.0032,dist+.0003*fine);
            board=hash(mod(floor(p),grid))-.5;
            if(pattern!=CHAR) st=vec2(uv.x,p.y/grid.y);
            st.y+=.35*board;
        }
        float flow=noise2(st,vec2(3,8))-.5;
        vec2 warp=st+vec2(0.,.063*flow+.005*(noise2(st,vec2(9,26))-.5));
        float ring=edge(34.*warp.y+.23*noise2(st,vec2(4,59)));
        float late=1.-smoothstep(.02,.21,ring);
        float fiber=noise2(warp,vec2(8,178))-.5;
        float pores=smoothstep(.62,.88,noise2(warp,vec2(39,273)))*(.55+late);
        detail=(1.04+.31*board+.17*flow+.28*fiber-.16*late-.23*pores)*(.54+.46*face);
        h=.81*face+.13*fiber-.21*pores-.06*late;
        r+=.08*board+.12*pores+.06*late+.17*(1.-face);
    }else if(pattern==ASHLAR || pattern==FORMED){
        if(pattern==ASHLAR) p.x+=.5*mod(floor(p.y),2.);
        float block=hash(mod(floor(p),grid))-.5;
        float dist=min(edge(p.x)/grid.x,edge(p.y)/grid.y);
        float broken=(.0005+.0012*wear)*grain+.00028*fine;
        face=smoothstep(.00055,.00255,dist+broken);
        if(pattern==ASHLAR){
            float bed=uv.y+.19*block+.021*macro+.002*grain;
            float calcite=noise2(vec2(uv.x,bed),vec2(7,68))-.5;
            detail=1.+.10*block+.065*calcite;
            h=.77*face+.09*calcite+.06*micro;
            r+=.065*block-.08*calcite;
        }else{
            vec2 tie=(abs(fract(p)-.5)-.37)/grid;
            float pit=1.-smoothstep(.0019,.0055,length(tie));
            face*=1.-.7*pit;
            detail=1.+.10*block-.09*pit;
            h=.52*face-.54*pit+.12*micro;
        }
        rgb*=.87+.13*face;
        r=mix(.88,r,face);
    }else if(pattern==BOND || pattern==FLEMISH || pattern==TILE){
        if(pattern==BOND || pattern==FLEMISH) p.x+=.5*mod(floor(p.y),2.);
        float dist=min(edge(p.x)/grid.x,edge(p.y)/grid.y);
        if(pattern==FLEMISH) dist=min(dist,edge(p.x-.667)/grid.x);
        face=smoothstep(.0018,.0048,dist+wear*.0012*grain);
        float tile=hash(mod(floor(p),grid))-.5;
        detail+=.23*tile;
        h=.92*face+.12*micro;
        rgb=mix(vec3(.68,.64,.565),rgb,face);
        r=mix(.89,r,face);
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
        float chip;
        detail=aggregate(uv,grain,fine,chip);
        divider=1.-smoothstep(.003,.006,min(line,edge(p.y)));
        m=.9*divider;
        h=.12*micro+.055*chip+.09*divider;
        r+=.23*chip+.065*divider;
    }else if(pattern==BRUSH){
        float satin=noise2(uv,vec2(3,69))-.5;
        float brush=noise2(uv,grid)-.5;
        float scratch=smoothstep(.73,.9,noise2(uv,vec2(19,478)));
        detail=1.+.095*satin+.16*brush-.13*scratch;
        h=brush+.3*satin-.52*scratch+.09*fine;
        r+=.12*satin+.14*brush+.07*scratch;
    }else if(pattern==STONE){
        vec2 strata=uv+vec2(0.,.028*(macro-.5)+.003*grain);
        float bands=noise2(strata,vec2(4,26))-.5;
        float bed=noise2(strata,grid)-.5;
        float openBed=1.-smoothstep(-.32,.10,bands+.5*bed);
        float pits=openBed*smoothstep(.72,.94,noise2(strata,vec2(72,202)));
        detail=1.+.13*bands+.09*bed-.17*pits;
        h=.12*bed+.075*micro-.49*pits;
        r+=.08*bed+.19*pits;
    }else if(pattern==STUCCO){
        float trowel=noise2(uv+vec2(.022*grain,.07*macro),grid)-.5;
        float sand=noise2(uv,vec2(161,171))-.5;
        float pore=smoothstep(.29,.48,sand+.25*fine);
        h=.50*trowel+.38*sand+.13*fine-.48*pore;
        detail=1.+.085*trowel+.035*sand-.06*pore;
        r+=.078*trowel+.085*pore;
    }else if(pattern==MARBLE){
        float cloud=noise2(uv,vec2(11,9))-.5;
        float drift=noise2(uv,vec2(21,18))-.5;
        float crystal=noise2(vec2(uv.x+uv.y,uv.y),vec2(123,72))-.5;
        float vein=p.x+p.y+.75*macro+.36*cloud+.24*drift+.12*grain+.055*crystal+.012*fine;
        float center=edge(vein);
        float density=smoothstep(.11,.71,macro+.62*cloud);
        float fissure=exp(-center*35.)*density;
        float branch=exp(-edge(vein+.72*cloud+.15*grain)*52.);
        float haze=exp(-center*9.)*(.63+density);
        detail=.99+.14*cloud+.06*drift+.035*crystal-.12*haze-.32*fissure-.22*branch;
        h=.10*grain-.07*branch-.15*fissure;
        r+=.055*cloud+.065*haze+.1*fissure;
    }else if(pattern==WEAVE){
        float warp=cos(TAU*(p.x+.16*grain));
        float weft=cos(TAU*(p.y+.16*grain));
        float over=.5+.5*cos((p.x+p.y)*TAU*.5);
        float slub=noise2(uv,vec2(9,158))-.5;
        h=.51*mix(warp,weft,over)+.23*fine;
        detail=1.+.15*h+.16*slub+.045*(over-.5);
        r+=.045*h;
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
    float exposure=sheltered?0.:wear*(1.-.8*metal);
    float dirt,rain;
    if(pattern==ASHLAR || pattern==FORMED || pattern==STONE || pattern==STUCCO ||
       (pattern==FLUTE && metal==0. && alpha==1.)){
        micro*=.42;
        float deposits=smoothstep(.55,.83,macro+.28*grain);
        float bloom=exposure*deposits*(.5+.5*streak);
        detail+=.10*bloom;
        r+=.11*bloom;
        dirt=exposure*(1.-face)*(.08+.11*streak);
        rain=exposure*smoothstep(.62,.94,streak)*(1.-deposits);
    }else{
        dirt=exposure*(1.-smoothstep(.0,.2,edge(uv.y)))*(.13+.22*streak);
        rain=exposure*smoothstep(.58,.9,streak)*smoothstep(.03,.22,uv.y)*(1.-smoothstep(.4,.97,uv.y));
    }
    float ao=.76+.24*face;
    float pond=wet*smoothstep(.25,.65,macro+.15*grain);
    detail*=1.+wear*(macro-.5)*.2+.085*micro-dirt-.21*rain;
    if(pattern==STUCCO && sheltered) detail=1.+.28*(detail-1.);
    detail*=mix(1.,ao,.22)*(1.-.42*pond);
    if(mask){
        if(pattern==ASHLAR || pattern==FORMED){
            rgb=vec3(mix(.69,.785,face));
            a=.58+.42*face;
        }else{
            rgb=vec3(mix(.64,.785,face));
            a=face;
        }
    }
    if(pattern==CHIPS){
        rgb=mix(rgb,vec3(.78,.55,.25),divider);
        if(mask) a=1.-divider;
    }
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
        "sheltered": mat.sheltered,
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
