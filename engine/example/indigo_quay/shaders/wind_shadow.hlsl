#define vertex_main ordinary_caster
#define fragment_main pigment_depth
#include "../../../shaders/masked_depth.hlsl"
#include "cloth_wind.hlsli"
Surface wind_shadow(Vertex v) {
    v.position+=cloth_offset(v.position,v.uv,mul(model,float4(0,0,0,1)).xyz,mask.y,mask.z);
    return ordinary_caster(v);
}
