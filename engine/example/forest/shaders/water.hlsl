#include "forest.hlsl"

COMBINED Texture2D<float4> banks : register(t2, space2);
COMBINED SamplerState bank_sampler : register(s2, space2);
COMBINED Texture2D<float4> slopes : register(t3, space2);
COMBINED SamplerState slope_sampler : register(s3, space2);
COMBINED Texture2D<float4> gravel : register(t4, space2);
COMBINED SamplerState gravel_sampler : register(s4, space2);

struct WaterPixel {
    ForestPixel p;
    float4 mirrored : TEXCOORD7;
    float2 bed_uv : TEXCOORD10;
    float plane_match : TEXCOORD11;
};

WaterPixel water_vertex(Vertex source) {
    WaterPixel v;
    v.p = forest_vertex(source);
    float4 world = mul(model,float4(source.position,1));
    v.mirrored = mul(bank_projection,world);
    v.bed_uv = (world.xz+floor_phase.xy)*float2(1.,-1.)/1.2;
    v.plane_match = saturate(1.-abs(world.y-bank_plane.x)*.65)*bank_plane.y;
    return v;
}

float2 ripple(float2 xy,float t,float rain) {
    // Both rain grids repeat after a 512 m render-origin phase wrap.
    float2 cell = frac(floor(xy)/256.);
    float3 h = frac(float3(cell.xyx)*float3(853.7,499.1,997.3));
    h = frac((h+h.yzx)*h.zxy*19.19);
    float2 r = frac(xy)-(.32+.36*h.xy);
    float radius = length(r);
    float age = frac(t+h.z);
    float band = (radius-.012-age*(.19+.09*h.x))/.037;
    float wave = cos(band*2.25)*exp2(-band*band*.43);
    return (r/max(radius,.025))*wave*(1.-age)*(.55+.45*h.y)*smoothstep(h.x-.22,h.x+.12,rain);
}

float4 water_fragment(WaterPixel v) : SV_Target0 {
    ForestPixel p = v.p;
    float d = max(.001,length(p.towards_eye));
    float3 view = p.towards_eye/d;
    float2 xz = p.normal.xz;
    float t = p.normal.y/1024.;
    float2 uv = xz/8.;
    float2 coarse = slopes.Sample(slope_sampler,uv+float2(-11.,5.)*t).rg*2.-1.;
    // Warped overlapping wave trains break up crests. Rotations, rates and
    // frequencies tile exactly when the wind clock or floating origin wraps.
    float2 chop_uv = float2(uv.x+uv.y,uv.y-uv.x)*3. + .065*coarse + float2(-23.,-39.)*t;
    float2 chop = slopes.Sample(slope_sampler,chop_uv).rg*2.-1.;
    float2 small = slopes.Sample(slope_sampler,uv*9.+.094*chop + float2(71.,-42.)*t).rg*2.-1.;
    if (p.color.g > .02) {
        // Advect capillary detail along a meandering channel. Alternating phases
        // fade before they restart, so a change of flow direction never tears.
        float a = frac(t*256.), b = frac(a+.5);
        float2 flow = .83*p.uv;
        float2 river_uv = uv*6. + .036*coarse;
        float2 advected = lerp(slopes.Sample(slope_sampler,river_uv-a*flow).rg,
                              slopes.Sample(slope_sampler,river_uv-b*flow).rg,abs(2.*a-1.));
        small = lerp(small,advected*2.-1.,p.color.g);
    }
    float2 slope = .055*coarse + .027*float2(chop.x-chop.y,chop.x+chop.y);
    slope += .014*small*(1.-smoothstep(12.,45.,d));
    slope += p.uv*(.024*chop.x+.016*small.y)*p.color.g;
    float rain = p.atmosphere.y;
    if (rain > .02 && d<23.) {
        float2 rings = ripple(xz*2.,t*1339.,rain) +
                       .64*ripple(xz.yx*1.5+.39,t*1091.,rain).yx;
        slope += .17*rings*(1.-smoothstep(6.,23.,d));
    }
    float3 n = normalize(float3(-slope.x,1.,-slope.y));
    float3 ray = reflect(-view,n);
    float2 sky_uv = float2(.5+atan2(ray.x,ray.z)*.15915494,.5-asin(clamp(ray.y,-1.,1.))*.31830989);
    float sun = saturate(dot(ray,p.light.xyz));
    float3 env = weather_sky(albedo.SampleLevel(surface_sampler,sky_uv,0.).rgb,ray.y,sun,p.atmosphere);
    float2 screen = v.mirrored.xy/max(v.mirrored.w,.001)*float2(.5,-.5)+.5;
    screen += slope*float2(.075,-.14)*smoothstep(.6,6.,d);
    float edge = saturate(min(min(screen.x,screen.y),min(1.-screen.x,1.-screen.y))*22.);
    float4 bank = banks.SampleLevel(bank_sampler,screen,0.);
    // The reflection is stored over transparent black, so its edge texels
    // already contain premultiplied color after bilinear filtering.
    env = lerp(env,bank.rgb+env*(1.-bank.a),edge*v.plane_match*step(.001,v.mirrored.w));
    float depth = saturate(p.color.r)*2.;
    float cosine = saturate(dot(n,view));
    float3 stone = gravel.Sample(gravel_sampler,v.bed_uv+slope*min(depth,.75)*.64).rgb;
    float shadow = canopy_visibility(p.light_clip,p.light.w,1.,false,max(15.,d),false);
    stone *= (.70 + .20*lerp(shadow,1.,p.atmosphere.x))*float3(.94,1.,.93);
    float3 attenuation = exp2(-depth*float3(4.9,2.2,1.9)/max(.46,cosine));
    float3 bottom = lerp(float3(.075,.190,.165),stone,attenuation);
    float fresnel = .025 + .88*pow(1.-cosine,4.8);
    float3 color = lerp(bottom,env,fresnel);
    color += (.03+.23*shadow)*pow(sun,225.)*(1.-p.atmosphere.x)*float3(1.,.87,.57);
    float forward_sun = saturate(-dot(view,p.light.xyz));
    color = aerial_perspective(color,p.atmosphere,p.fog_heights,d,forward_sun);
    return float4(ground_air(p,color,d,forward_sun),1.);
}
