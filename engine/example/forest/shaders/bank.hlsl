// Low-resolution mirrored bank. The target's alpha leaves an opening for
// the sky panorama wherever the mirrored ray clears the actual tree line.
#include "forest.hlsl"

struct BankPixel {
    float4 position : SV_Position;
    float2 uv : TEXCOORD0;
    float3 tint : TEXCOORD1;
    float above : TEXCOORD2;
    float ridge_visibility : TEXCOORD3;
};

BankPixel bank_vertex(Vertex source) {
    BankPixel p;
    float4 world = mul(model,float4(source.position,1.));
    p.position = mul(bank_projection,world);
    p.above = world.y-bank_plane.x;
    p.uv = source.uv;
    float3 n = normalize(normal_x.xyz*source.normal.x + normal_y.xyz*source.normal.y +
                         normal_z.xyz*source.normal.z + float3(0,1e-6,0));
    p.ridge_visibility=-1.;
    if (tint_mode.w == -2.) {
        float3 mirror_eye=eye_ambient.xyz;
        mirror_eye.y=2.*bank_plane.x-mirror_eye.y;
        float4 face=alpine_face(source.color*tint_mode.rgb,n,world.xyz,mirror_eye);
        p.position.z=alpine_depth(p.position.w);
        p.tint=face.rgb;
        p.ridge_visibility=face.a;
        return p;
    }
    p.position.z *= foreground_depth;
    float3 illumination = lerp(float3(.64,.68,.70) + .30*saturate(dot(n,sun_texel.xyz)),
                               float3(.70,.74,.75),conditions.x);
    p.tint = source.color * tint_mode.rgb * (tint_mode.w < .5 ? float3(1,1,1) : illumination);
    if (tint_mode.w == 10.) p.tint = source.color.rgg*tint_mode.rgb*illumination;
    if (tint_mode.w == 6. || tint_mode.w == 9.) {
        p.uv = (world.xz+floor_phase.xy)*float2(1.,-1.)/1.2;
        p.tint = illumination * lerp(float3(.46,.41,.33),float3(.29,.41,.26),source.uv.y);
    }
    return p;
}

float4 bank_fragment(BankPixel p) : SV_Target0 {
    clip(p.above+.035);
    if (p.ridge_visibility>=0.)
        return float4(p.tint*p.ridge_visibility,p.ridge_visibility);
    float4 texel = albedo.Sample(surface_sampler,p.uv);
    clip(texel.a-.49);
    return float4(p.tint*texel.rgb,1.);
}
