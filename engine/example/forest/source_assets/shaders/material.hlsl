// The specimen turntable shares Alderwatch's sun, shadow depth and vertex format.
#include "../../shaders/forest.hlsl"

COMBINED Texture2D<float4> detail_tex : register(t2, space2);
COMBINED SamplerState detail_sampler : register(s2, space2);
COMBINED Texture2D<float4> moss_color : register(t3, space2);
COMBINED SamplerState moss_sampler : register(s3, space2);
COMBINED Texture2D<float4> moss_detail : register(t4, space2);
COMBINED SamplerState moss_data_sampler : register(s4, space2);

float3 perturb_normal(ForestPixel p, float3 normal, float2 xy) {
    float3 px = -ddx(p.towards_eye), py = -ddy(p.towards_eye);
    float2 tx = ddx(p.uv), ty = ddy(p.uv);
    float det = tx.x * ty.y - tx.y * ty.x;
    float3 tangent = px * ty.y - py * tx.y;
    tangent -= normal * dot(tangent, normal);
    if (abs(det) < 1e-12 || dot(tangent, tangent) < 1e-20)
        return normal;
    tangent = normalize(tangent) * sign(det);
    float3 v_axis = (py * tx.x - px * ty.x) * sign(det);
    float3 b = cross(normal, tangent);
    // The source maps encode positive green toward the top of the PNG.
    b *= -sign(dot(b, v_axis));
    return normalize(tangent * xy.x + b * xy.y + normal * sqrt(saturate(1.-dot(xy,xy))));
}

float4 material_fragment(ForestPixel p) : SV_Target0 {
    float mode = p.mode_ambient.x;
    float4 pigment = albedo.Sample(surface_sampler, p.uv);
    if (mode < .5) return float4(p.color * pigment.rgb, 1.);
    clip(pigment.a - .42);
    bool leaf = mode > 1.5 && mode < 2.5;
    bool floor = mode > 2.5;
    float4 data = detail_tex.Sample(detail_sampler, p.uv);
    float3 tint = p.color;
    if (floor) {
        float2 moss_uv = p.uv * (1.20 / .90);
        float4 moss = moss_detail.Sample(moss_data_sampler, moss_uv);
        float weight = smoothstep(.20, .78, p.color.r + .24 * (moss.a - data.a));
        pigment.rgb = lerp(pigment.rgb, moss_color.Sample(moss_sampler, moss_uv).rgb, weight);
        data = lerp(data, moss, weight);
        tint = p.color.ggg;
    }
    float3 n = normalize(p.normal);
    if (!leaf) n = perturb_normal(p, n, (data.rg * 255. - 128.) / 127.);
    float3 l = p.light.xyz, v = normalize(p.towards_eye);
    float visibility = canopy_visibility(p.light_clip, p.light.w, abs(dot(n,l)), leaf, length(p.towards_eye));
    float nl = dot(n,l);
    float fill_level = saturate(n.y * .5 + .5);
    float3 fill = lerp(float3(.31,.28,.23),float3(.53,.59,.64),fill_level);
    float direct = leaf ? saturate((nl + .26)/1.26) : saturate(nl);
    float3 illumination = fill + visibility * direct * float3(1.19,1.08,.88);
    if (leaf) {
        float back = saturate(-dot(v,l));
        illumination += visibility * (.12 + .62 * back * back) * saturate(.45 - nl) * float3(.71,.81,.34);
    }
    float3 radiance = pow(max(0.,pigment.rgb * tint),2.2) * illumination;
    // Rough bark, soil and moss catch soft dielectric highlights at grazing angles.
    if (!leaf) {
        float rough = clamp(data.b, .22, 1.);
        float power = lerp(90., 5., rough * rough);
        float3 half_v = normalize(v + l);
        float spec = .018 * (1.-.74*rough) * pow(saturate(dot(n,half_v)),power);
        radiance += spec * visibility * saturate(nl);
    }
    return float4(pow(max(0.,radiance),1./2.2),1.);
}
