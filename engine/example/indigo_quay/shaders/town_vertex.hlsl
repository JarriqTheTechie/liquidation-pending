#include "cloth_wind.hlsli"
struct Vertex {
    float3 position:TEXCOORD0; float3 color:TEXCOORD1; float2 uv:TEXCOORD2; float3 normal:TEXCOORD3;
#ifdef INSTANCED
    float4 axis_x:TEXCOORD4; float4 axis_y:TEXCOORD5; float4 axis_z:TEXCOORD6; float4 origin:TEXCOORD7; float4 tint:TEXCOORD8;
#endif
};
struct Surface {
    float4 pos:SV_Position; float2 uv:TEXCOORD0; float4 color:TEXCOORD1; float3 world:TEXCOORD2;
    float3 n:TEXCOORD3; float3 shadow:TEXCOORD4; float4 sun:TEXCOORD5; float2 flags:TEXCOORD6;
};
cbuffer ObjectData:register(b0,space1) {
    float4x4 clip_matrix;
#ifdef INSTANCED
    float4 sun;
#else
    float4 tint,nx,ny,nz,sun;
    float4x4 object_to_shadow;
#endif
};
cbuffer Placement:register(b1,space1) {float4x4 placement;};
cbuffer Wind:register(b2,space1) {float4 breeze;};
Surface town_vertex(Vertex v){
    Surface s;
    s.uv=v.uv; s.sun=sun; s.flags=float2(.5,1);
#ifdef INSTANCED
    float3 x=v.axis_x.xyz,y=v.axis_y.xyz,z=v.axis_z.xyz;
    v.position+=cloth_offset(v.position,v.uv,v.origin.xyz,breeze.x,breeze.y);
    s.world=x*v.position.x+y*v.position.y+z*v.position.z+v.origin.xyz;
    s.pos=mul(clip_matrix,float4(s.world,1));s.shadow=mul(placement,float4(s.world,1)).xyz;
    s.n=(cross(y,z)*v.normal.x+cross(z,x)*v.normal.y+cross(x,y)*v.normal.z)*sign(dot(x,cross(y,z)));
    s.color=float4(v.color*v.tint.rgb,1);
#else
    v.position+=cloth_offset(v.position,v.uv,mul(placement,float4(0,0,0,1)).xyz,breeze.x,breeze.y);
    float4 p=float4(v.position,1);
    s.pos=mul(clip_matrix,p);s.world=mul(placement,p).xyz;s.shadow=mul(object_to_shadow,p).xyz;
    s.n=nx.xyz*v.normal.x+ny.xyz*v.normal.y+nz.xyz*v.normal.z;s.color=float4(v.color*tint.rgb,1);
#endif
    return s;
}

