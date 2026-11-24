// Recycle a fixed world-anchored volume around the observer. Hardware depth
// clips streaks behind terrain, branches and the surface of the water.
#include "forest.hlsl"

struct RainPixel {
    float4 position : SV_Position;
    float2 uv : TEXCOORD0;
    float opacity : TEXCOORD1;
};

RainPixel rain_vertex(Vertex source) {
    RainPixel result;
    float3 span = float3(32.,16.,32.);
    float3 base = source.position + float3(.875,-8.,.375)*weather_place.w;
    float3 eye_phase = eye_ambient.xyz + float3(weather_place.y,0,weather_place.z);
    float3 delta = (frac((base-eye_phase)/span + .5)-.5)*span;
    float distance_to_eye = length(delta);
    float2 right = floor_phase.zw;
    float width = max(.006,distance_to_eye*.00046)*(.8+.4*source.color.x);
    float3 world = eye_ambient.xyz + delta + source.uv.y*(.17+.21*source.color.y)*float3(-.11,1.,-.047);
    world.xz += right * ((source.uv.x*2.-1.)*width);
    result.position = mul(view_projection,float4(world,1));
    result.position.z *= foreground_depth;
    result.uv = source.uv;
    result.opacity = (.24 + .20*source.color.z) * (1.-smoothstep(10.,15.5,length(delta.xz))) *
                     (1.-smoothstep(6.,7.9,abs(delta.y))) * smoothstep(.42,1.3,distance_to_eye);
    return result;
}

float4 rain_fragment(RainPixel p) : SV_Target0 {
    float along = 1.-abs(p.uv.y*2.-1.);
    float across = 1.-abs(p.uv.x*2.-1.);
    return float4(.71,.78,.81,p.opacity*along*across);
}
