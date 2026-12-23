#version 330
uniform mat4 camera;
uniform float cut_y;
uniform bool sectionBlock;
in vec3 point;
in vec3 normal;
// Ordinary meshes supply only X. Sewn panels carry their original UVs in YZ.
in vec3 tone;
in vec3 center;
in vec3 size;
in vec4 tint;
in vec4 orient;
out vec3 world;
out vec3 local;
out vec3 branch_uv;
out vec3 branch_right;
out vec3 n;
out vec4 color;
flat out int surface;
flat out int materialLayer;
flat out int atlasCell;
flat out vec3 dimensions;
flat out float topY;
void main(){
    vec3 c=cos(orient.xyz),s=sin(orient.xyz);
    mat3 axes=mat3(c.y*c.z,c.x*s.z+s.x*s.y*c.z,s.x*s.z-c.x*s.y*c.z,
        -c.y*s.z,c.x*c.z-s.x*s.y*s.z,s.x*c.z+c.x*s.y*s.z,s.y,-s.x*c.y,c.x*c.y);
    dimensions=size;
    local=point;
    if(tone.y>=1.)local.xy=vec2(tone.y-1.5,1.5-tone.z);
    surface=int(orient.w)&31;
    materialLayer=((int(orient.w)>>5)&127)-1;
    atlasCell=int(orient.w)>>12;
    vec3 vertex=point;
    vec3 direction=normal;
    if(surface==18){
        // Match sprays.FAN and CUP in both color and shadow passes. Keep
        // local.z unchanged to distinguish the two tangent frames.
        if(atlasCell<2){
            float bend=atlasCell==0 ? 1. : -1.;
            vertex.z=point.z==0. ? -.5*bend : .4*bend+.2*point.z;
            float slope=.9*bend+.1*sign(normal.z);
            direction=sign(normal.z)*vec3(2.*slope*point.xy,1.);
        }
        atlasCell &= 3;
    }
    world=center+axes*(vertex*size);
    n=normalize(axes*(direction/size));
    vec2 tile=vec2(atlasCell%2,1-atlasCell/2);
    branch_uv=vec3((tile+.5+.98*point.xy)*.5,float(materialLayer));
    branch_right=axes[0];
    topY=center.y+.5*dot(size,abs(vec3(axes[0].y,axes[1].y,axes[2].y)));
    // Reuse upright blocks' clipped top faces for a plan-view cut outline.
    // The side faces retain their original texture and lighting coordinates.
    if(sectionBlock && n.y>.99999 && normal.y==1. && topY>cut_y && topY-size.y<cut_y){
        world.y=cut_y-.0001;
        surface=17;
    }
    color=vec4(tint.rgb*tone.x,tint.a);
    gl_Position=camera*vec4(world,1);
}
