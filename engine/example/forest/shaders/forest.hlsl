// Alderwatch uses a fixed late-afternoon sun. Both passes share its exact projection.
cbuffer ObjectData : register(b0, space1) {
    column_major float4x4 model;
    float4 normal_x, normal_y, normal_z;
    float4 tint_mode;
};

cbuffer FrameData : register(b1, space1) {
    column_major float4x4 view_projection;
    column_major float4x4 light_projection;
    float4 eye_ambient;    // world-space eye, diffuse fill
    float4 sun_texel;      // unit direction toward the sun, shadow texel size
    float4 conditions;     // cloud cover, precipitation, wetness, valley mist
    float4 weather_place;  // local mist ceiling, bounded X/Z origin phases, time
    float4 floor_phase;    // ground texture X/Z phase, camera right X/Z
    float4 haze_domain;    // seeded phase of the drifting valley fog pockets
    column_major float4x4 bank_projection;
    float4 bank_plane;     // local water elevation, reflection validity
    float4 camera_light;   // camera position in the sun's orthographic clip space
};

#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> albedo : register(t0, space2);
COMBINED SamplerState surface_sampler : register(s0, space2);
COMBINED Texture2D<float4> light_depth : register(t1, space2);
COMBINED SamplerState depth_sampler : register(s1, space2);

struct Vertex {
    float3 position : TEXCOORD0;
    float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2;
    float3 normal : TEXCOORD3;
};

struct ForestPixel {
    float4 position : SV_Position;
    float2 uv : TEXCOORD0;
    float3 color : TEXCOORD1;
    float3 normal : TEXCOORD2;
    float3 towards_eye : TEXCOORD3;
    float3 light_clip : TEXCOORD4;
    nointerpolation float4 light : TEXCOORD5;
    nointerpolation float2 mode_ambient : TEXCOORD6;
    nointerpolation float4 atmosphere : TEXCOORD8;
    float2 fog_heights : TEXCOORD9;
    nointerpolation float3 light_eye : TEXCOORD12;
};

// The physical divide is kilometres away. Give the playable landscape 99.5%
// of D16, then map the massif into its own ordered depth interval behind it.
// The original near/far frustum and its walking/collision surfaces stay intact.
static const float foreground_depth = .995;
float alpine_depth(float w) {
    return w*(.9951+.00472*saturate((w-1500.)/9500.));
}

float4 alpine_face(float3 albedo_color, float3 normal, float3 world, float3 observer) {
    float nl = saturate(dot(normal,sun_texel.xyz));
    float3 light = lerp(float3(.36,.44,.57)+nl*float3(1.19,1.04,.80),
                       float3(.62,.69,.76),conditions.x);
    float3 base = albedo_color*sqrt(light);
    float d = length(world-observer);
    float2 center = mul(model,float4(0,0,0,1)).xz;
    float sector = length(center-observer.xz);
    float extent = smoothstep(2550.,4350.,sector)*(1.-smoothstep(8600.,12000.,sector));
    float lower = exp2(-max(0.,observer.y-weather_place.x)*.099);
    float depth = .00010+.00034*conditions.x+.00076*conditions.y+.00096*conditions.w*lower;
    return float4(base,extent*exp2(-d*depth));
}

ForestPixel forest_vertex(Vertex source) {
    ForestPixel result = (ForestPixel)0;
    float4 world = mul(model, float4(source.position, 1));
    result.position = mul(view_projection, world);
    result.uv = source.uv;
    result.color = source.color * tint_mode.rgb;
    result.mode_ambient = float2(tint_mode.w, eye_ambient.w);
    result.towards_eye = eye_ambient.xyz - world.xyz;
    result.light = sun_texel;
    result.light_eye = camera_light.xyz;
    result.light_clip = mul(light_projection, world).xyz;
    result.atmosphere = conditions;
    if (conditions.x>=0.) {
        if (tint_mode.w == -2.) {
            result.position.z=alpine_depth(result.position.w);
            float3 n=normalize(normal_x.xyz*source.normal.x+normal_y.xyz*source.normal.y+normal_z.xyz*source.normal.z);
            float4 face=alpine_face(result.color,n,world.xyz,eye_ambient.xyz);
            result.color=face.rgb;
            result.uv.x=face.a;
        } else if (tint_mode.w == -1.) {
            result.position.z=result.position.w*.99998;
        } else {
            result.position.z*=foreground_depth;
        }
    }
    result.fog_heights = float2(eye_ambient.y, world.y) - weather_place.x;
    if (conditions.w > .01) {
        // Slow waves change the depth of the mist across a valley. Evaluate both
        // ends of the viewing ray in absolute, periodic XZ to survive rebasing.
        float2 phase = float2(dot(eye_ambient.xz+weather_place.yz,float2(3.,-2.)),
                              dot(world.xz+weather_place.yz,float2(3.,-2.))) * (.0122718463);
        float t = weather_place.w * (.00613592315);
        result.fog_heights -= (3.1*sin(phase+t*5.+haze_domain.x)
                              +1.4*sin(2.*phase-t*3.-haze_domain.x)) * conditions.w;
    }
    if (tint_mode.w >= 0.5) {
        result.normal = normal_x.xyz * source.normal.x + normal_y.xyz * source.normal.y
                      + normal_z.xyz * source.normal.z;
        if (tint_mode.w == 7.)
            result.normal = float3(world.x + weather_place.y, weather_place.w, world.z + weather_place.z);
    }
    return result;
}

float depth_test(float2 uv, float receiver_depth) {
    float2 rg = light_depth.SampleLevel(depth_sampler, uv, 0).rg;
    return step(receiver_depth, dot(rg, float2(65280.0, 255.0) / 65535.0));
}

float canopy_visibility(float3 light_clip, float texel, float facing_sun, bool leaf, float distance_to_eye,
                        bool wide_kernel = true) {
    float2 uv = light_clip.xy * float2(0.5, -0.5) + 0.5;
    if (any(uv < texel * 2) || any(uv > 1.0 - texel * 2)
        || light_clip.z <= 0 || light_clip.z >= 1)
        return 1;

    float depth = light_clip.z - 0.00015 - 0.00038 * (1.0 - saturate(facing_sun));
    // Far overlapping boughs need only determine whether direct light reaches the needles.
    [branch] if ((leaf && distance_to_eye >= 9.0) || distance_to_eye >= 42.0)
        return depth_test(uv, depth);

    float2 grid = uv / texel - 0.5;
    [branch] if (!wide_kernel || leaf || distance_to_eye >= 13.0) {
        // A gather per packed depth channel supplies four true depth comparisons.
        float4 rg_hi = light_depth.GatherRed(depth_sampler, uv);
        float4 rg_lo = light_depth.GatherGreen(depth_sampler, uv);
        float4 tests = step(depth, (rg_hi * 65280.0 + rg_lo * 255.0) / 65535.0);
        float2 f = frac(grid);
        return lerp(lerp(tests.w, tests.z, f.x), lerp(tests.x, tests.y, f.x), f.y);
    }

    float2 middle = floor(grid + 0.5);
    float2 offset = grid - middle;
    // A quadratic B-spline varies continuously as the receiver crosses texels.
    // A footprint of three texels resolves a branch and softens the gaps between needles.
    float2 low = 0.5 * (0.5 - offset) * (0.5 - offset);
    float2 high = 0.5 * (0.5 + offset) * (0.5 + offset);
    float3 wx = float3(low.x, 1.0 - low.x - high.x, high.x);
    float3 wy = float3(low.y, 1.0 - low.y - high.y, high.y);
    float2 origin = (middle - 0.5) * texel;
    float visible = 0;
    [unroll] for (int y = 0; y < 3; ++y) {
        [unroll] for (int x = 0; x < 3; ++x)
            visible += wx[x] * wy[y] * depth_test(origin + float2(x, y) * texel, depth);
    }
    return visible;
}

// Screen-space differentials reconstruct a surface gradient in world metres.
// This handles tapered trunks, mirrored UVs and nonuniform model scales.
float3 bark_normal(float3 normal, float3 towards_eye, float2 height_delta, float relief) {
    float3 dx = -ddx(towards_eye), dy = -ddy(towards_eye);
    float3 along_x = cross(dy, normal), along_y = cross(normal, dx);
    float area = dot(dx, along_x);
    if (abs(area) < 1.0e-9)
        return normal;
    float3 slope = (along_x * height_delta.x + along_y * height_delta.y) * (relief / (0.43 * area));
    // Fine ridges near the edge of a silhouette can span a complete pixel.
    slope *= rsqrt(max(1.0, dot(slope, slope) / 0.81));
    return normalize(normal - slope);
}

float3 air_color(float cloud, float toward_sun) {
    // A low sun warms the forward-scattered aerosol light. Looking away
    // through the same volume retains the cooler color of the sky.
    float phase = toward_sun*toward_sun;
    float3 fair = lerp(float3(.47,.58,.66),float3(.82,.74,.60),phase*phase);
    return lerp(fair, float3(.60,.66,.68), cloud);
}

float3 weather_sky(float3 image, float elevation, float toward, float4 weather) {
    float altitude = saturate(elevation);
    float veil = dot(image,float3(.24,.59,.17));
    float3 horizon = air_color(weather.x,toward);
    float3 overcast = lerp(horizon,float3(.36,.42,.47),sqrt(altitude));
    float3 sky = lerp(image,overcast*(.91+.12*veil),weather.x);
    return lerp(sky,horizon,(1.-smoothstep(0.,.24,altitude))*(.12+.75*max(weather.x,weather.w)));
}

float3 aerial_perspective(float3 color, float4 weather, float2 heights, float d, float toward_sun) {
    float cloud = weather.x;
    if (cloud < 0.0)
        return lerp(color, air_color(0,toward_sun), .21 * smoothstep(19,125,d));
    // Integrate near, middle and far samples of the valley layer. Upward looks
    // escape the mist; level sightlines through the banks retain it.
    float3 layer = exp2(-max(0.,float3(heights.x,(heights.x+heights.y)*.5,heights.y))*.16);
    float density = .00085 + .00038*(1.-cloud)*toward_sun*toward_sun
                    + .0021*cloud + .0065*weather.y + .039*weather.w*dot(layer,float3(.2,.6,.2));
    float transmission = exp2(-density * max(0.,d-2.2));
    return lerp(air_color(cloud,toward_sun), color, transmission);
}

// Estimate single scattering through the first 40 m of valley air. Three
// samples of the actual canopy shadow along the eye ray split illuminated
// air from shadow; higher elevations, rain and side views skip the samples.
float3 ground_air(ForestPixel p,float3 color,float d,float toward_sun) {
    float cloud = p.atmosphere.x;
    float distance_in_air = min(d,40.);
    float midpoint = lerp(p.fog_heights.x,p.fog_heights.y,.5*distance_in_air/d);
    float layer = 1.-smoothstep(1.,16.,midpoint);
    float beam = (1.-smoothstep(.34,.87,cloud))*(1.-p.atmosphere.y)*layer;
    float gate = smoothstep(.48,.84,toward_sun)*smoothstep(3.,13.,d);
    [branch] if (cloud < 0. || beam*gate < .025) return color;

    // A normalized Henyey-Greenstein lobe with g = .5, peaking at the sun.
    float denom = 1.25-toward_sun;
    float phase = .125*rsqrt(denom)/denom;
    float3 path = (p.light_clip-p.light_eye)*(distance_in_air/d);
    float exposed = 0.;
    [unroll] for (int i=0;i<3;++i) {
        float3 sample_pos = p.light_eye+path*((i+.5)/3.);
        float2 uv = sample_pos.xy*float2(.5,-.5)+.5;
        float edge = saturate((1.-max(abs(sample_pos.x),abs(sample_pos.y)))*15.);
        exposed += edge * depth_test(uv,sample_pos.z-.00018);
    }
    float density = .0014 + .0032*p.atmosphere.w + .0009*p.atmosphere.z;
    float scattering = min(.13, distance_in_air*density) * (exposed/3.) * phase*beam*gate;
    return color+float3(1.,.84,.61)*scattering*(1.-.55*saturate(color));
}


float4 woodland_light(ForestPixel pixel, float3 base, float3 normal, float3 view,
                      float distance_to_eye, float visible, bool leaf, float specular) {
    float3 sun = pixel.light.xyz;
    float nl = dot(normal, sun);
    float sky = saturate(0.5 + 0.5 * normal.y);
    float ambient = saturate(pixel.mode_ambient.y);
    float3 fill = lerp(float3(0.25, 0.24, 0.20), float3(0.35, 0.44, 0.50), sky) * ambient;
    float cloud = max(0.,pixel.atmosphere.x);
    float fair = pixel.atmosphere.x >= 0. ? 1.-smoothstep(.12,.90,cloud) : 0.;
    // Separate diffuse hemispherical fill from the much warmer solar beam.
    // An occluded low surface retains reflected skylight and some litter bounce.
    float3 open_sky = lerp(float3(.22,.213,.18),float3(.34,.45,.57),sky)*ambient;
    float3 sheltered = open_sky*float3(.67,.74,.81);
    fill = lerp(fill,lerp(sheltered,open_sky,.12+.88*visible),fair);
    float direct = max(nl, 0.0);
    if (leaf) {
        // The diffuse wrap covers small, rounded needles carried on a larger bough mesh.
        direct = saturate((nl + 0.25) / 1.25);
    }
    // Clear sun reflected from the surrounding canopy and litter still reaches
    // shaded faces. This is irradiance: the display conversion below takes its
    // square root. Keep slightly more warm bounce beneath foliage and retain
    // the original exposure of bark and stones in the direct solar beam.
    float sunlit = smoothstep(.025,.45,visible*direct);
    float3 bounce = lerp(float3(.112,.096,.062),float3(.196,.196,.140),sky);
    fill += fair*(1.-sunlit)*ambient*bounce;
    float3 sun_color = lerp(float3(1.91,1.55,1.11),float3(2.92,2.22,1.48),fair);
    float3 illumination = fill + visible * direct * sun_color;
    float toward_sun = saturate(-dot(view, sun));
    if (leaf) {
        // Light passing through a leaf warms its underside along the sight line to the sun.
        float forward = toward_sun * toward_sun * toward_sun;
        float back = saturate(0.28 - nl);
        float3 thin = lerp(float3(.79,.69,.24),float3(1.14,1.27,.54),fair);
        illumination += visible*(.15+.85*forward)*(.20+.8*back)*thin;
    }
    float wetness = pixel.atmosphere.z;
    // Cloud cover scatters the direct beam while wet surfaces darken and develop a grazing sheen.
    illumination = lerp(illumination, fill * 1.42 + float3(.16,.19,.21) * (.62 + .38*sky), .80*cloud);
    base *= 1.0 - wetness*(leaf ? .10 : .23);
    float film = (leaf ? .035 : .071) * wetness * (.3+.7*sky) * pow(1.-saturate(dot(normal,view)),3.);
    float3 lit = base * sqrt(max(illumination, 0.0));
    lit += specular*(1.-cloud*.65) + film*float3(.79,.90,1.);
    // Preserve grain on pale stones and sun-facing bark in the SDR swapchain.
    float peak = max(lit.r,max(lit.g,lit.b));
    float high = max(0.,peak-.83);
    lit *= 1.-fair*(high/(.17+high))*(high/max(.001,peak));
    lit = aerial_perspective(lit,pixel.atmosphere,pixel.fog_heights,distance_to_eye,toward_sun);
    return float4(ground_air(pixel,lit,distance_to_eye,toward_sun),1);
}

float4 forest_fragment(ForestPixel pixel) : SV_Target0 {
    float distance_to_eye = max(length(pixel.towards_eye), 0.001);
    float3 view = pixel.towards_eye / distance_to_eye;
    if (pixel.mode_ambient.x == -2.) {
        float toward = saturate(-dot(view,pixel.light.xyz));
        float2 uv = float2(.5+atan2(-view.x,-view.z)*.15915494,
                           .5+asin(clamp(view.y,-1.,1.))*.31830989);
        float3 pano = albedo.SampleLevel(surface_sampler,uv,0.).rgb;
        float3 sky = weather_sky(pano,-view.y,toward,pixel.atmosphere);
        float3 distant = lerp(sky,pixel.color,pixel.uv.x);
        return float4(ground_air(pixel,distant,distance_to_eye,toward),1.);
    }
    float4 sample_color = albedo.Sample(surface_sampler, pixel.uv);
    clip(sample_color.a - 0.5);
    float3 base = pixel.color * sample_color.rgb;
    float mode = pixel.mode_ambient.x;
    if (mode < .5) {
        float cloud = pixel.atmosphere.x;
        if (cloud < 0.) return float4(base,1);
        float toward = saturate(-dot(view,pixel.light.xyz));
        if (mode < -.5) {
            return float4(ground_air(pixel,weather_sky(base,-view.y,toward,pixel.atmosphere),distance_to_eye,toward),1);
        }
        float3 distant = aerial_perspective(base*(1.-.20*cloud),pixel.atmosphere,
                                           pixel.fog_heights,distance_to_eye,toward);
        return float4(ground_air(pixel,distant,distance_to_eye,toward),1);
    }
    float3 sun = pixel.light.xyz;
    float3 normal = normalize(pixel.normal + float3(0, 1.e-7, 0));
    float geometric_sun = dot(normal, sun);
    bool botanical = mode > 1.5 && mode < 2.5;
    bool bark = botanical && pixel.uv.y < 1.0 / 3.0 && pixel.uv.x < 2.0 / 3.0;
    bool leaf = mode > 4.5 || (botanical && pixel.uv.y >= 1.0 / 3.0
             && (pixel.uv.y < 2.0 / 3.0 || pixel.uv.x < 2.0 / 3.0));
    float visible = canopy_visibility(pixel.light_clip, pixel.light.w, abs(geometric_sun), leaf, distance_to_eye);
    if (bark && distance_to_eye < 23.0) {
        float2 height_delta = float2(ddx(sample_color.a), ddy(sample_color.a));
        float relief = pixel.uv.x < 1.0 / 3.0 ? 0.014 : 0.0045;
        normal = bark_normal(normal, pixel.towards_eye, height_delta,
                             relief * (1.0 - smoothstep(7.0, 23.0, distance_to_eye)));
    }

    return woodland_light(pixel, base, normal, view, distance_to_eye, visible, leaf, 0.0);
}
