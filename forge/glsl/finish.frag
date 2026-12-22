#version 330
uniform sampler2D scene;
uniform sampler2D depths;
uniform sampler2D normals;
uniform sampler2D grain;
uniform mat3 basis;
uniform vec2 px;
uniform vec2 offset;
uniform vec2 slope;
uniform float nearPlane;
uniform float radius;
uniform bool fast;
uniform bool evening;
uniform bool night;
uniform bool coast;
in vec2 uv;
out vec4 frag;

float linearDepth(vec2 st){
    return nearPlane / max(1.-texture(depths,st).r, .00001);
}
vec3 point(vec2 st){
    return vec3((st*2.-1.-offset)*slope,-1.)*linearDepth(st);
}
float occlusion(vec2 pos){
    vec3 p=point(pos);
    vec3 ns=texture(normals,pos).xyz*2.-1.;
    vec3 normal=basis*normalize(ns);
    float r=min(radius*.075,4.);
    float spread=clamp(r/(-p.z*slope.y*2.),.003,.12);
    float angle=6.283*fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711,.00583))));
    vec2 stepDir=vec2(cos(angle),sin(angle));
    float occ=0.;
    int samples=fast?5:18;
    for(int i=1;i<=samples;i++){
        stepDir=mat2(-.7374,.6755,-.6755,-.7374)*stepDir;
        float f=(float(i)-.5)/float(samples);
        vec2 tc=pos+stepDir*vec2(px.x/px.y,1.)*(spread*f*f+px.y*1.45);
        vec3 v=point(tc)-p;
        float l=length(v);
        occ+=max(0.,dot(normal,v)/max(l,.002)-.13)*(1.-smoothstep(.0,r*1.6,l));
    }
    return clamp(1.-occ*(2.35/float(samples)),.33,1.);
}
vec3 film(vec3 x){
    // A soft shoulder keeps detail in bright cladding and warm luminaires.
    x=max(vec3(0.),x-.004);
    return clamp((x*(2.1*x+.33))/(x*(2.08*x+1.21)+.22),0.,1.);
}
void main(){
    vec3 mainColor=texture(scene,uv).rgb;
    float z=texture(depths,uv).r;
    if(z>.999995){
        vec3 view=transpose(basis)*normalize(vec3((uv*2.-1.-offset)*slope,-1.));
        vec3 top=evening?vec3(.096,.18,.38):vec3(.135,.35,.66);
        vec3 haze=evening?vec3(1.51,.86,.54):vec3(1.1,1.14,1.19);
        if(night){
            top=vec3(.009,.017,.058);
            haze=vec3(.038,.067,.132);
        }
        mainColor=mix(haze,top,sqrt(clamp(view.y*3.7,0.,1.)));
        vec2 st=view.xz*.063/(max(view.y,0.)+.056);
        float cloud=texture(grain,st).b*.64+texture(grain,st*2.3).b*.36;
        mainColor=mix(mainColor,haze*1.3,smoothstep(.49,.71,cloud)*smoothstep(.0,.17,view.y)*.73);
        if(coast && !night){
            float y=max(view.y,0.);
            vec3 deep=evening?vec3(.051,.052,.304):vec3(.066,.385,.925);
            vec3 band=evening?vec3(.875,.174,.4):vec3(.14,.65,1.);
            vec3 horizon=evening?vec3(2.65,.69,.24):vec3(1.,1.24,1.45);
            mainColor=mix(mix(horizon,band,smoothstep(-.01,.16,y)),deep,smoothstep(.05,.39,y));
            float cirrus=texture(grain,st*vec2(.69,1.13)).b*.48+texture(grain,st*2.9).b*.34+texture(grain,st*7.).b*.18;
            mainColor=mix(mainColor,evening?vec3(2.25,.84,.65):vec3(1.8),smoothstep(.52,.71,cirrus)*.62);
        }
    }else{
        vec3 a=texture(scene,uv+vec2(px.x,0)).rgb;
        vec3 b=texture(scene,uv-vec2(px.x,0)).rgb;
        vec3 c=texture(scene,uv+vec2(0,px.y)).rgb;
        vec3 d=texture(scene,uv-vec2(0,px.y)).rgb;
        vec3 avg=(a+b+c+d)*.25;
        mainColor=mix(mainColor,avg,fast?.36:.19);
        float ao=occlusion(uv);
        mainColor*=mix(ao,1.,smoothstep(.9,2.3,mainColor.r)*.48);
        mainColor+=max(avg-.88,vec3(0.))*.085;
    }
    if((coast && evening) || night){
        vec3 nearGlow=textureLod(scene,uv,3.3).rgb;
        vec3 glow=textureLod(scene,uv,5.3).rgb;
        mainColor+=.18*max(nearGlow-.235,vec3(0.))+.19*max(glow-.185,vec3(0.));
    }
    mainColor*=1.145-.53*dot(uv-.5,uv-.5);
    vec3 result=pow(film(mainColor),vec3(1./2.2));
    result=mix(vec3(dot(result,vec3(.2126,.7152,.0722))),result,.94);
    frag=vec4(clamp((result-.46)*1.09+.46,0.,1.),1.);
}
