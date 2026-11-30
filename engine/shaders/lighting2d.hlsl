struct PointLight2D {
    float4 center_radius; // Camera-relative X, Y, and inverse radius.
    float4 color;
};
cbuffer Lighting2DData : register(b0, space3) {
    float4 ambient_count;
    PointLight2D lights[8];
};
float3 illumination(float2 location) {
    float3 color = ambient_count.rgb;
    for (uint i = 0; i < (uint)ambient_count.w; ++i) {
        float falloff = saturate(1 - distance(location, lights[i].center_radius.xy) * lights[i].center_radius.z);
        color += lights[i].color.rgb * falloff * falloff;
    }
    return saturate(color);
}
