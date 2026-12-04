struct PointLight2D {
    float4 center_radius; // Camera-relative X, Y, and inverse radius.
    float4 color;
};
cbuffer Lighting2DData : register(b0, space3) {
    float4 ambient_count;
    PointLight2D lights[8];
    float4 shadow_count;
    float4 shadow_edges[32];
    float4 directional_count;
    float4 directional_lights[8]; // Direction/elevation followed by RGB intensity.
};
float cross2(float2 a, float2 b) { return a.x * b.y - a.y * b.x; }
bool blocked(float2 source, float2 destination) {
    float2 ray = destination - source;
    for (uint i = 0; i < (uint)shadow_count.x; ++i) {
        float4 segment = shadow_edges[i];
        float2 edge = segment.zw - segment.xy;
        float divisor = cross2(ray, edge);
        if (abs(divisor) < 0.00001) continue;
        float2 offset = segment.xy - source;
        float t = cross2(offset, edge) / divisor;
        float u = cross2(offset, ray) / divisor;
        if (t > 0.0001 && t < 0.9999 && u >= 0 && u <= 1) return true;
    }
    return false;
}
float3 illumination_normal(float2 location, float3 normal, float strength) {
    float3 color = ambient_count.rgb;
    for (uint i = 0; i < (uint)ambient_count.w; ++i) {
        float falloff = saturate(1 - distance(location, lights[i].center_radius.xy) * lights[i].center_radius.z);
        if (falloff > 0 && blocked(lights[i].center_radius.xy, location)) continue;
        float diffuse = saturate(dot(normal, normalize(float3(lights[i].center_radius.xy-location, lights[i].center_radius.w))));
        color += lights[i].color.rgb * falloff * falloff * lerp(1, diffuse, strength);
    }
    for (uint j=0;j<(uint)directional_count.x;++j) {
        float3 direction=normalize(directional_lights[j*2].xyz);
        if (blocked(location, location+direction.xy*100000.0)) continue;
        color += directional_lights[j*2+1].rgb * lerp(1, saturate(dot(normal,direction)),strength);
    }
    return saturate(color);
}
float3 illumination(float2 location) {return illumination_normal(location,float3(0,0,1),0);}
