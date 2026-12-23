#version 330
uniform mat4 light;
uniform vec3 sun;
uniform vec3 eye;
uniform sampler2DShadow depth_map;
uniform sampler2D grain;
uniform sampler2DArray albedo_array;
uniform sampler2DArray normal_array;
uniform sampler2DArray orm_array;
uniform sampler2DArray emissive_array;
// Studs per tile, tint mask, exposure (-1 indoor, 0 facade, 1 paving), mapping mode.
uniform vec4 material_info[64];
uniform vec4 print_rect[51];
uniform float weathering;
uniform float wetness;
uniform float radius;
uniform float cut_y;
uniform bool evening;
uniform bool night;
uniform bool grid;
uniform bool surroundings;
uniform vec3 site;
uniform vec2 viewport;
uniform bool mirrorPass;
uniform sampler2D mirror;
uniform vec4 fixtures[32];
uniform int lamp_count;
uniform vec4 lamp_colors[32];
in vec3 world;
in vec3 local;
in vec3 branch_uv;
in vec3 branch_right;
in vec3 n;
in vec4 color;
flat in int surface;
flat in int materialLayer;
flat in int atlasCell;
flat in vec3 dimensions;
flat in float topY;
layout(location=0) out vec4 frag;
layout(location=1) out vec4 normals;
const vec3 sectionInk=vec3(1.25,.225,.038);

float rand(vec2 p){
    vec3 t=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
    t+=dot(t,t.yzx+33.33);
    return fract((t.x+t.y)*t.z);
}
float shadow(vec3 w, float nd){
    vec3 uv=(light*vec4(w,1)).xyz*.5+.5;
    if (max(abs(uv.x-.5),abs(uv.y-.5))>.497 || abs(uv.z-.5)>.499) return 1.;
    float bias=.00013+.00053*(1.-abs(nd));
    vec2 spread=vec2(.00056,0.);
    float total=0.;
    for(int i=0;i<9;i++){
        total+=texture(depth_map,vec3(uv.xy+spread,uv.z-bias));
        spread=mat2(.709,-.802,.802,.709)*spread;
    }
    return total/9.;
}
float lines(vec2 uv){
    vec2 d=abs(fract(uv-.5)-.5) / max(fwidth(uv),vec2(.0001));
    return 1.-min(min(d.x,d.y),1.);
}
vec3 sky(vec3 ray){
    float h=max(0.,ray.y);
    vec3 top=evening?vec3(.12,.21,.37):vec3(.23,.43,.67);
    vec3 horizon=evening?vec3(1.51,.86,.54):vec3(1.1,1.14,1.19);
    if(night){
        top=vec3(.009,.017,.058);
        horizon=vec3(.038,.067,.132);
    }
    vec3 result=mix(horizon,top,sqrt(clamp(h*2.,0.,1.)));
    vec2 uv=ray.xz*.067/(h+.026);
    float clouds=texture(grain,uv).b*.68+texture(grain,uv*2.2).b*.32;
    float scatter=pow(max(0.,dot(ray,sun)),7.);
    result=mix(result,horizon*1.23,smoothstep(.49,.73,clouds)*smoothstep(0.,.13,h)*.62);
    return result+scatter*(night?vec3(.027,.042,.068):vec3(.7,.45,.28));
}
// A distant, hazy tree line and varied tower heights for reflected scenery.
vec3 environment(vec3 r){
    float u=atan(r.x,r.z);
    vec3 result=sky(r);
    float height=.034+pow(rand(vec2(floor(u*17.),2.)),2.)*.23;
    vec2 uv=vec2(u,.4*r.y);
    float horizon=height+.011*texture(grain,uv*4.).g;
    float window=step(.64,rand(floor(vec2(u*235.,r.y*122.))));
    vec3 town=vec3(.17,.215,.26)+vec3(window*.085+.11*rand(vec2(floor(u*17.))));
    if(night)town=town*.075+window*vec3(.19,.11,.045);
    float trees=-.054+.25*(texture(grain,uv*vec2(.83,2.7)).b-.4);
    vec3 grove=night?vec3(.009,.015,.019):vec3(.055,.085,.068);
    town=mix(grove,town,smoothstep(trees-.01,trees+.01,r.y));
    return mix(town,result,smoothstep(horizon-.005,horizon+.005,r.y));
}
vec3 linearRGB(vec3 rgb){
    return mix(rgb/12.92,pow((rgb+.055)/1.055,vec3(2.4)),step(vec3(.04045),rgb));
}
vec3 fresnelSchlick(vec3 f0,float cosine){
    return f0+(1.-f0)*pow(1.-clamp(cosine,0.,1.),5.);
}
// Cook-Torrance, GGX distribution and Schlick-Smith visibility.
// Key and fixture intensities are calibrated for unit Lambertian reflectance.
vec3 directLight(vec3 N,vec3 V,vec3 L,vec3 albedo,float rough,float metal){
    float nl=max(dot(N,L),0.);
    if(nl<=0.)return vec3(0.);
    float nv=max(dot(N,V),.001);
    vec3 H=normalize(L+V);
    float nh=max(dot(N,H),0.);
    float a2=pow(rough,4.);
    float denom=nh*nh*(a2-1.)+1.;
    float piD=a2/max(denom*denom,1e-8);
    float k=(rough+1.)*(rough+1.)*.125;
    float vis=.25/(mix(nv,1.,k)*mix(nl,1.,k));
    vec3 F=fresnelSchlick(mix(vec3(.04),albedo,metal),dot(V,H));
    vec3 diffuse=(1.-F)*(1.-metal)*albedo;
    return nl*diffuse+min(nl*piD*vis*F,vec3(6.));
}
// Same dominant-axis box projection as compiler/uv.py. Positive V points
// up on every wall. The bitangent follows the surface on pitched roofs.
vec3 mappedNormal(vec3 N,float tile,int mode,out vec3 address){
    vec3 a=abs(N);
    vec3 U,V;
    if(a.x>=max(a.y,a.z)){
        U=vec3(0.,0.,-sign(N.x)); V=vec3(0.,1.,0.);
    }else if(a.y>=a.z){
        U=vec3(sign(N.y),0.,0.); V=vec3(0.,0.,-1.);
    }else{
        U=vec3(sign(N.z),0.,0.); V=vec3(0.,1.,0.);
    }
    address=vec3(vec2(dot(world,U),dot(world,V))/tile,float(materialLayer));
    if(mode==2 || mode==3){
        // Upper windows use four rows, road decals use the first of two.
        vec2 cell=vec2(atlasCell%4,atlasCell/4);
        vec2 panel=mode==2?local.xy:vec2(local.x,-local.z);
        vec2 gridSize=vec2(4.,mode==2?4.:2.);
        address.xy=(vec2(cell.x,gridSize.y-1.-cell.y)+.5+.95*panel)/gridSize;
    }else if(mode==4){
        address.xy=.5+local.xy;
    }else if(mode==6 || mode==7){
        // Same object-local projections as the compiler's printed furniture.
        int id=atlasCell;
        vec2 panel=vec2(local.x,-local.y);
        if(id<16){
            if(abs(local.y)>.49999 || local.z<-.49999){
                id=28;
                panel=local.z<-.49999 ? local.xy : local.xz;
            }else if(local.z<.47499){
                panel.x=-.475+.015*local.z;
            }
        }else if(id==16 || id==17 || id==23 || id==26){
            panel=local.xz;
            if(id<18 && local.y<.49999)id=30;
        }else if(id==29)panel=vec2(-panel.y,panel.x);
        vec4 rect=print_rect[id];
        address.xy=rect.xy+rect.zw*clamp(panel+.5,0.,1.);
        if(mode==7){
            vec2 q=floor(2.*rect.xy);
            float page=q.x+2.*q.y;
            if(page>0.)address.z=float(textureSize(albedo_array,0).z)-4.+page;
            address.xy=2.*address.xy-q;
        }
        address.y=1.-address.y;
    }
    vec3 T=normalize(cross(V,N));
    vec3 bump=texture(normal_array,address).rgb*2.-1.;
    return normalize(mat3(T,cross(N,T),N)*bump);
}
void main(){
    if(cut_y>0. && world.y>cut_y)discard;
    vec3 branch=vec3(0.);
    if(surface==18){
        vec4 leaf=texture(albedo_array,branch_uv);
        if(leaf.a<.4)discard;
        branch=leaf.rgb*color.rgb;
    }
    vec3 normal=normalize(n);
    if(surface==17){
        // Trace the perimeter without filling large clipped solids over the floor plan.
        vec2 inset=(.5-abs(local.xz))*dimensions.xz;
        vec2 edge=inset/clamp(fwidth(local.xz)*dimensions.xz,vec2(.06),vec2(.39));
        if(min(edge.x,edge.y)>1.05)discard;
        frag=vec4(sectionInk,1.);
        normals=vec4(.5,1.,.5,1.);
        return;
    }
    if(mirrorPass){
        if(world.y<1.18)discard;
        vec3 albedo=pow(surface==18?branch:color.rgb,vec3(2.2));
        float intensity=(surface==2)?4.8:(surface==15?1.52:(night?.14:evening?.28:.63));
        vec3 glow=vec3(0.);
        if(materialLayer>=0 && material_info[materialLayer].w==4. && local.z>.4999){
            glow=linearRGB(texture(emissive_array,vec3(.5+local.xy,float(materialLayer))).rgb)*4.;
        }
        frag=vec4(albedo*intensity+glow,1.);
        return;
    }
    vec3 view=normalize(eye-world);
    float nd=dot(normal,sun);
    float aoSun=shadow(world,nd);
    vec3 base=color.rgb;
    float alpha=color.a;
    vec3 dominant=abs(normal);
    vec2 uv=dominant.y>.71?world.xz:(dominant.x>.71?world.zy:world.xy);
    vec3 noise=texture(grain,uv*.07).rgb-.5;
    float broad=texture(grain,uv*.012).b-.5;
    float fine=texture(grain,uv*.19).r-.5;
    if(surface==16){
        if(dot(eye.xz,world.xz)>0.)discard;
        vec2 gl=uv/(radius*.11);
        vec2 unit=fract(gl*vec2(2.,1.48));
        float pane=step(.19,unit.x)*step(.31,unit.y)*step(unit.y,.93);
        float hash=rand(floor(gl*vec2(2.,1.48)));
        vec3 tint=mix(base,vec3(.20,.26,.32)+hash*.1,pane);
        if(night)tint*=vec3(.21,.26,.38);
        if(evening&&hash>.78)tint=mix(tint,vec3(.98,.74,.44),pane);
        vec3 haze=evening?vec3(.7,.52,.49):vec3(.63,.78,.95);
        if(site.z>=4.)haze=evening?vec3(.52,.27,.405):vec3(.45,.69,.84);
        if(night)haze=vec3(.024,.039,.083);
        float fog=clamp(.49+length(world.xz)/radius*.045-world.y/radius*.11,.55,.96);
        frag=vec4(mix(tint*tint*(.57+.72*max(nd,0.)),haze,fog),1.);
        normals=vec4(normal*.5+.5,1.);
        return;
    }
    float rough=.7;
    float metal=0.;
    float occlusion=1.;
    vec3 emission=vec3(0.);
    vec3 geometric=normal;
    bool exposed=false;
    bool sheltered=false;
    int mode=materialLayer>=0?int(material_info[materialLayer].w):0;
    if(mode==3 && geometric.y<.95)discard;
    if(surface==18){
        vec3 bump=texture(normal_array,branch_uv).rgb*2.-1.;
        vec3 tangent=normalize(branch_right-normal*dot(branch_right,normal));
        vec3 side=cross(normal,tangent)*sign(local.z);
        normal=normalize(normal+.84*(tangent*bump.x+side*bump.y));
        base=branch;
        vec3 orm=texture(orm_array,branch_uv).rgb;
        rough=orm.g;
        occlusion=orm.r;
    }else if(materialLayer>=0 && (mode!=4 || local.z>.4999)){
        vec4 info=material_info[materialLayer];
        vec3 address;
        normal=mappedNormal(geometric,info.x,mode,address);
        vec4 paint=texture(albedo_array,address);
        vec3 orm=texture(orm_array,address).rgb;
        emission=linearRGB(texture(emissive_array,address).rgb);
        rough=clamp(orm.g,.05,1.);
        metal=orm.b;
        occlusion=orm.r;
        exposed=info.z>.5;
        sheltered=info.z<0.;
        if(mode>=2){
            base=paint.rgb;
            if(mode==3){
                alpha*=paint.a;
                if(alpha<.015)discard;
            }
            if(mode==2 && !evening)emission*=.13;
        }else if(info.y>.5){
            // The neutral tint substrate is sRGB 200. Keep mortar and
            // untinted metal details independent of the instance palette.
            base=paint.rgb*mix(vec3(1.),base*(255./200.),paint.a);
        }else{
            base=mix(base,paint.rgb,.52);
        }
        if(mode==1){
            float angle=clamp(dot(view,normal),0.,1.);
            base*=.88+.29*cos(9.*angle+vec3(.7,2.8,5.));
        }
        // World-space weathering breaks tile repetition. Concentrate
        // splashback near grade and gravity streaks below ledges.
        float wall=1.-abs(geometric.y);
        float splash=(1.-smoothstep(.1,2.9,world.y+noise.b*.9))*wall;
        float rain=texture(grain,vec2(uv.x*.169,world.y*.006)).g;
        float drip=smoothstep(.54,.87,rain)*wall*(1.-smoothstep(.0,3.,topY-world.y));
        float wear=sheltered?0.:weathering*(1.-.7*metal);
        base*=1.+wear*(.36*broad-.32*splash-.21*drip);
        rough=clamp(rough+wear*(.12*splash+.14*noise.b),.05,1.);
        base=clamp(base,.016,.97);
    }else if(surface==0 || surface==3 || surface==7 || surface==10 || surface==14){
        float strength=surface==7?.76:.38;
        base*=1.+strength*(.52*noise.g+.4*noise.b+.52*fine+.34*broad+.4*noise.r);
        if(surface==10){
            vec2 tile=uv/vec2(3.6,1.8);
            tile.x+=.5*mod(floor(tile.y),2.);
            base*=.95+.085*rand(floor(tile))-.16*lines(tile);
        }
        if(surface==0){
            float dist=length(world.xz)/radius;
            base*=.96+.08*rand(floor(uv/7.))-.085*lines(uv/7.);
            if(surroundings){
                vec2 far=abs(uv)-site.xy;
                float street=world.z-site.y;
                if(site.z==1. && street> -5.5 && street<17.){
                    base=vec3(.235,.24,.25)*(.97+.21*noise.b+.43*fine+.23*noise.g+.17*noise.r);
                    if(abs(street-5.)<.15 || abs(street-5.49)<.15)base=vec3(.74,.62,.38);
                    if(abs(street-15.)<.13 || (abs(street+1.)<.12 && fract(world.x/22.)<.46))base=vec3(.8,.8,.77);
                }
                if(site.z==2.){
                    vec2 road=abs(mod(far+65.,104.)-52.);
                    float edge=max(far.x,far.y);
                    vec3 paving=base;
                    if(min(road.x,road.y)<13.){
                        base=vec3(.243,.251,.26)*(.98+.38*noise.g+.34*fine);
                        if(min(road.x,road.y)<.53 && max(road.x,road.y)>18.)base=vec3(.74,.62,.38);
                    }else{
                        base=mix(base,vec3(.38,.435,.30)*(1.+.3*noise.b+.16*fine),smoothstep(19.,22.,min(road.x,road.y)));
                    }
                    base=mix(base,paving,.75*smoothstep(0.,1.,edge/radius));
                }
                if(site.z==3.&&max(far.x,far.y)>7.&&max(far.x,far.y)<24.){
                    float streetEdge=max(far.x,far.y);
                    base*=.45;
                    if(abs(streetEdge-15.5)<.12 || abs(streetEdge-15.95)<.12)base=vec3(.74,.62,.38);
                }
                if(site.z>=4.){
                    float curb=site.z==4.?34.:17.;
                    float center=site.z==4.?45.:33.;
                    if(world.z>curb){
                        base=vec3(.226,.236,.29)*(.97+.21*noise.b+.43*fine+.23*noise.g+.17*noise.r);
                        if(abs(world.z-center)<.125 || abs(world.z-center-.57)<.125)base=vec3(.82,.64,.37);
                    }
                }
                if(site.z<4. && site.z!=2. && (site.z!=1.||street < -5.5) && max(far.x,far.y)>(site.z==1.?13.:31.)){
                    base=mix(base,vec3(.355,.407,.26)*(.95+.22*broad+.32*noise.b+.28*noise.g),
                      smoothstep(.0,.48,(max(far.x,far.y)-(site.z==1.?13.:31.))/radius));
                }
                base*=.85+.17*smoothstep(.0,.14,dist);
            }
            if(grid)base+=vec3(.24,.32,.39)*lines(uv/5.)*exp(-.32*dist);
        }
    }else if(surface==4 || surface==5){
        vec2 wood=uv;
        if(dimensions.y<min(3.,max(dimensions.x,dimensions.z))&&dominant.y<.6)wood=wood.yx;
        wood.x+=.085*texture(grain,wood*.017).g;
        vec3 fibres=texture(grain,wood*vec2(.12,.005)).rgb;
        base*=.77+.27*fibres.r+.13*fibres.g+.12*fibres.b+.24*broad;
        if(surface==5)base*=.96+.085*rand(vec2(floor(wood.x/.55)))-.13*lines(vec2(wood.x/.55,wood.y/18.));
        rough=.5;
    }else if(surface==6){
        vec2 bricks=uv/vec2(.8,.31);
        bricks.x+=.5*mod(floor(bricks.y),2.);
        vec2 edge=min(fract(bricks),1.-fract(bricks))*vec2(.8,.31);
        float grout=1.-smoothstep(.006,.024,min(edge.x,edge.y));
        float fade=1.-smoothstep(.28,1.3,length(fwidth(bricks)));
        base*=1.+.17*noise.b+.14*noise.g+fade*(.18*(rand(floor(bricks))-.5)-grout*.4);
    }else if(surface==8 || surface==9){
        base*=.98+.38*noise.g+.29*noise.b+.47*fine+.26*broad;
    }else if(surface==11){
        rough=.33;
        metal=.54;
    }
    bool road=surface==0 && base.g<=base.b*1.08;
    bool paving=world.y<1.5&&(road||surface==3||surface==7||surface==10);
    bool rainPaving=wetness>0. && (paving||exposed) && geometric.y>.95;
    float film=0.;
    if(rainPaving){
        float basin=broad+noise.b*.57+noise.g*.18+wetness*.47-.32;
        float puddle=smoothstep(-.068,.049,basin)*smoothstep(.0,.42,wetness);
        // Also reflect wherever the baker has already flattened the substrate.
        if(exposed)puddle=max(puddle,1.-smoothstep(.10,.27,rough));
        film=mix(.46*wetness,1.,puddle);
        normal=normalize(mix(normal,geometric,puddle));
        rough=mix(mix(rough,.34,wetness),.077,puddle);
    }
    nd=dot(normal,sun);
    vec3 key=evening?vec3(1.86,.855,.355):vec3(1.57,1.32,1.04);
    vec3 ambient=evening?vec3(.145,.181,.27):vec3(.295,.367,.49);
    if(site.z>=4.){
        ambient=evening?vec3(.24,.216,.434):vec3(.36,.46,.58);
        key=evening?vec3(1.36,.49,.22):vec3(1.83,1.46,1.03);
    }
    if(night){
        key=vec3(.18,.244,.395);
        ambient=vec3(.059,.092,.168);
    }
    ambient*=.79+.31*normal.y-.065*normal.x+.04*normal.z;
    // A shaded room receives warm reflected light instead of an open blue sky.
    if(sheltered && !night)
        ambient=mix(ambient,vec3(.295,.253,.206),.68*(1.-aoSun));
    vec3 albedo=linearRGB(max(base,vec3(.001)))*(1.-.42*film);
    vec3 radiance=albedo*(1.-metal)*ambient*occlusion;
    radiance+=key*aoSun*directLight(normal,view,sun,albedo,rough,metal);
    if(surface==18){
        // Diffuse light transmitted through the reverse side of a thin
        // leaf. Use the same sun visibility as the front to prevent leaks.
        float back=max(-dot(normal,sun),0.);
        float scatter=.22+.31*pow(max(dot(-view,sun),0.),3.);
        vec3 through=mix(albedo,sqrt(albedo)*albedo,.45);
        radiance+=through*key*aoSun*back*scatter;
        radiance+=albedo*ambient*occlusion*(.28-.16*normal.y);
    }
    if((evening || sheltered) && surface!=9 && surface!=0){
        for(int i=0;i<lamp_count;i++){
            if(cut_y>0. && fixtures[i].y>cut_y)continue;
            vec3 delta=fixtures[i].xyz-world;
            float range=fixtures[i].w;
            float falloff=max(0.,1.-length(delta)/range);
            if(falloff>0. && falloff<1.){
                vec3 lit=directLight(normal,view,normalize(delta),albedo,rough,metal);
                radiance+=lit*lamp_colors[i].rgb*lamp_colors[i].a*(evening?2.9:1.75)*falloff*falloff;
            }
        }
    }
    vec3 reflected=reflect(-view,normal);
    float fresnel=pow(clamp(1.-dot(view,normal),0.,1.),4.);
    if(metal>.01 || (materialLayer>=0 && rough<.55)){
        vec3 F=fresnelSchlick(mix(vec3(.04),albedo,metal),dot(view,normal));
        vec3 env=mix(environment(reflected),ambient,rough*rough);
        radiance+=env*F*occlusion*(1.-.48*rough);
    }
    if(surface==1 || surface==12){
        bool water=surface==12;
        if(water){
            reflected.xz+=noise.rg*.12;
            reflected.y+=.11*noise.b;
        }else{
            reflected.y+=.115+.014*sin(23.*local.x+5.*local.y)*sin(local.y*3.1)+.017*noise.b;
        }
        vec3 env=environment(reflected);
        float sheen=water?.24:.27;
        vec3 body=water?albedo*(.9+.6*noise.b+.7*noise.g):albedo*vec3(.53,.59,.64)*(.86+.16*local.y);
        if(night)body*=vec3(.15,.18,.26);
        radiance=mix(body,radiance,materialLayer>=0?.45:0.);
        radiance=mix(radiance,env*vec3(.53,.77,.95)*(.53+.47*aoSun),sheen+fresnel*.46);
        vec3 glint=night?vec3(.21,.28,.41):vec3(1.,.9,.65);
        radiance+=glint*pow(max(dot(reflected,sun),0.),220.)*aoSun;
        alpha+=fresnel*(1.-alpha)*.73;
    }else if(surface==2){
        radiance=albedo*(evening?2.25:1.6);
        if(site.z>=4. && evening)radiance=pow(base,vec3(2.9))*5.8;
    }else if(surface==15){
        float glow=1.-length(local.xy*vec2(.84,1.25)-vec2(0,.28));
        float curtain=smoothstep(.25,.42,abs(local.x))*(.13+.08*sin(world.x*19.));
        radiance=albedo*vec3(1.4,1.,.64)*(.34+glow*.76-curtain)*(evening?1.65:1.);
    }else if(surface==9 || surface==18){
        // Transmission through leaves lets the silhouette pick up sunlight.
        float canopy=materialLayer>=0?(.75+.25*local.y)*occlusion:1.;
        radiance=albedo*canopy*(ambient*.87+key*(.08+abs(nd))*(.08+.92*aoSun));
        vec3 backlight=night?vec3(.018,.026,.009):vec3(.19,.23,.025);
        radiance+=backlight*pow(max(dot(-sun,view),0.),3.)*aoSun*(surface==18?.35:1.);
    }
    radiance+=emission*(evening?2.6:1.);
    float dist=length(world-eye)/radius;
    float fog=surface==0?smoothstep(3.05,9.,dist):.008*smoothstep(.8,4.,dist);
    if(surface==0){
        vec3 city=environment(-view);
        radiance=mix(radiance,mix(sky(-view),city,.16),fog);
    }else radiance=mix(radiance,night?vec3(.038,.067,.132):vec3(.63,.73,.85),fog);
    bool coastalRoad=site.z>=4. && evening && (surface==0||surface==7) && world.z>17.;
    if((coastalRoad || rainPaving) && geometric.y>.9){
        vec2 screen=gl_FragCoord.xy/viewport;
        vec2 warp=(vec2(noise.g+.45*fine,noise.r+noise.b)+vec2(fine,broad)*.54)*vec2(.009,.069);
        warp*=1.-.85*film;
        vec3 wet=textureLod(mirror,screen+warp,2.25-1.91*film).rgb;
        wet+=textureLod(mirror,screen+warp*.64,3.6-1.74*film).rgb;
        if(rainPaving){
            float sheen=film*(.22+.78*sqrt(fresnel))*(1.-fog);
            vec3 skyLight=sky(reflected);
            vec3 mirrorLight=paving?wet*(.22+.08*noise.r):skyLight*.21;
            radiance+=sheen*(skyLight*(night?.60:.11)+mirrorLight);
        }else{
            radiance+=wet*(.084+.088*noise.r+.059*noise.b)*smoothstep(.0,.19,screen.y+.08);
        }
    }
    if(cut_y>0. && topY>cut_y && abs(normal.y)<.97 && surface!=9 && surface!=8 && surface!=18){
        float width=clamp(fwidth(world.y),.045,.38);
        float line=1.-smoothstep(.4,1.65,(cut_y-world.y)/width);
        radiance=mix(radiance,sectionInk,line);
        alpha=mix(alpha,1.,line);
    }
    frag=vec4(radiance,alpha);
    normals=vec4(normal*.5+.5,alpha);
}
