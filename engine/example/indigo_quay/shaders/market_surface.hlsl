// Varyings have the same semantics as the engine's skinned/cutout vertex programs.
struct PaintedSurface {
    float4 position : SV_Position;
    float2 uv : TEXCOORD0;
    float4 color : TEXCOORD1;
    float3 world : TEXCOORD2;
    float3 normal : TEXCOORD3;
    float3 shadow : TEXCOORD4;
    float4 sun : TEXCOORD5;
    float2 flags : TEXCOORD6;
};

#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> albedo : register(t0,space2);
COMBINED SamplerState pigment_sampler : register(s0,space2);
COMBINED Texture2D<float4> shadow_map : register(t1,space2);
COMBINED SamplerState shadow_sampler : register(s1,space2);
COMBINED Texture2D<float4> stone : register(t2,space2);
COMBINED SamplerState stone_sampler : register(s2,space2);
COMBINED Texture2D<float4> stone_relief : register(t3,space2);
COMBINED SamplerState relief_sampler : register(s3,space2);

// Opaque world alpha stores the permitted bleed. The final window always writes alpha one.
cbuffer Paint : register(b1,space3) {
    float4 eye_and_role;       // cloth 0, skin 1, hair 2, metal 3, brocade 4, town 5, foliage 6, paving 7, water 8
    float4 shadow_and_quality; // texel size, Cinematic flag, receive shadows, cast/market protection
};

float visibility_at(float2 uv, float z) {
    float2 packed = shadow_map.SampleLevel(shadow_sampler, uv, 0).rg;
    return step(z,dot(packed,float2(65280,255)/65535.));
}

float shadow_visibility(float3 sc, float nl) {
    if (shadow_and_quality.z < .5 || any(abs(sc.xy) >= 1) || sc.z <= 0 || sc.z >= 1)
        return 1;
    float2 uv=sc.xy*float2(.5,-.5)+.5;
    float slope=sqrt(saturate(1-nl*nl));
    float z=sc.z-(.00012+min(.00085,slope*shadow_and_quality.x*1.1));
    float texel=shadow_and_quality.x;
    // Interpolating compared depths softens a shadow across texels without averaging packed depth.
    float2 grid=uv/texel-.5, frac_grid=frac(grid);
    float2 p=(floor(grid)+.5)*texel;
    float2 dx=float2(texel,0), dy=float2(0,texel);
    float vis=lerp(lerp(visibility_at(p,z),visibility_at(p+dx,z),frac_grid.x),
                   lerp(visibility_at(p+dy,z),visibility_at(p+dx+dy,z),frac_grid.x),frac_grid.y);
    if (shadow_and_quality.y>.5 && vis>.001 && vis<.999) {
        float penumbra=visibility_at(uv+texel*float2(-1.45,-.55),z)+visibility_at(uv+texel*float2(.55,-1.45),z)
                      +visibility_at(uv+texel*float2(1.45,.55),z)+visibility_at(uv+texel*float2(-.55,1.45),z);
        vis=lerp(vis,penumbra*.25,.40);
    }
    return lerp(vis,1,smoothstep(.92,.995,max(abs(sc.x),abs(sc.y))));
}

float grain_width(float3 p) {
    // Frequencies stay in world metres. The uneven lines follow each actual stone relief.
    return sin(p.x*1.33+p.z*.37)+sin(p.z*1.61-p.x*.51)+.4*sin(p.x*3.9+p.z*2.2);
}

float4 painted(PaintedSurface s) : SV_Target0 {
    float4 texel=albedo.Sample(pigment_sampler,s.uv);
    clip(texel.a*s.color.a-s.flags.x);
    float role=eye_and_role.w;
    bool skin=role==1, hair=role==2, metal=role==3, foliage=role==6, pavement=role==7;
    bool structure=role==5;
    float3 n=normalize(s.normal+1e-9), light=normalize(s.sun.xyz);
    float3 base=texel.rgb*s.color.rgb;
    float nl=dot(n,light);
    if(foliage) nl=abs(nl); // Paper-thin painted leaves catch transmitted light on the back as well.
    float visible=shadow_visibility(s.shadow,saturate(nl));
    float2 cell=floor(s.uv*4);
    float2 chip=frac(s.uv*4);
    if(pavement && cell.x==0 && cell.y==3 && chip.x>.5 && chip.y<.5) {
        float2 coords=s.world.xz;
        // The authored route sheet follows the stone geometry continuously from landing to square.
        float gate=grain_width(s.world);
        float2 route_uv=saturate((coords+12)/float2(24,130));
        float3 pigment=stone.Sample(stone_sampler,route_uv).rgb*float3(.986,.923,1.078);
        float2 slope=stone_relief.Sample(relief_sampler,coords*.78).rg*2-1;
        float up=smoothstep(.62,.97,n.y);
        nl=dot(normalize(n+up*float3(slope.x,0,slope.y)*.17),light);
        float3 var=lerp(float3(1,1,1),clamp(texel.rgb/float3(.90,.81,.66),.65,1.3),.3);
        base=lerp(base,pigment*var*lerp(1.,s.color.rgb,.48),up);
        float slate=saturate((.97-n.y)*2.1)*smoothstep(-.25,1.25,gate);
        base=lerp(base,base*float3(.66,.73,.93),.68*slate);
    }
    // Wrap the terminator over curved limbs, joinery bevels and leaf clusters.
    // Cast-shadow visibility stays separate from the smooth form light.
    float wrapped=saturate(nl*.5+.5);
    float key=lerp(.26,.99,smoothstep(.10,.91,wrapped))*visible;
    if(skin) key=lerp(.50,1,smoothstep(.08,.86,wrapped))*visible;
    float y=dot(base,float3(.26,.60,.14));
    // Cool transparent pigment over the surface paint; warmer light reveals the original hue.
    float floor_light=saturate(s.sun.w);
    float3 shadow_ink=lerp(float3(.34,.40,.63),float3(.73,.76,.91),floor_light);
    float3 pool=lerp(float3(.42,.47,.71),float3(.59,.63,.79),floor_light);
    float3 shade=lerp(base*shadow_ink,pool*(.24+.72*y),.24+.23*smoothstep(.34,.83,y));
    if(skin) shade=lerp(shade,base*float3(.88,.79,.88),.46);
    float3 sunlit=base*float3(1.080,1.040,.986);
    sunlit+=float3(.029,.023,.014)*smoothstep(.17,.72,y);
    float3 color=lerp(shade,sunlit,key);

    float3 to_eye=eye_and_role.xyz-s.world;
    float distance2=dot(to_eye,to_eye);
    float3 v=to_eye*rsqrt(max(.0001,distance2));
    if(hair||metal){
        float gloss=saturate(dot(n,normalize(v+light)));
        float stripe=smoothstep(.74,.82,gloss)*(1-smoothstep(.86,.94,gloss));
        color+=(hair?stripe*.035:smoothstep(.88,.99,gloss)*.16)*float3(.76,.82,1)*(.45+.55*visible);
    }
    if (role==8) color=lerp(base,color,.68);
    // Distance thins the pigment in the same way as a background wash. Preserve foreground values.
    float air=smoothstep(210.,7200.,distance2);
    color=lerp(color,lerp(float3(.76,.77,.80),float3(.91,.85,.73),key),air*.48);
    bool sign=structure && (cell.y==2 || (cell.x==0 && cell.y==3 && frac(s.uv.y*4)>.5));
    float bleed=role<5 ? (skin||role==4 ? .06f:.25f) : (sign?.12f:foliage?.43f:.86f);
    return float4(saturate(color),bleed);
}

