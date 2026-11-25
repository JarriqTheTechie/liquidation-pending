#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> frame : register(t0,space2);
COMBINED SamplerState linear_clamp : register(s0,space2);
COMBINED Texture2D<float> depths : register(t1,space2);
COMBINED SamplerState depth_clamp : register(s1,space2);
COMBINED Texture2D<float4> paper : register(t2,space2);
COMBINED SamplerState paper_repeat : register(s2,space2);
cbuffer Resolve : register(b0,space3) { float4 pixel; float4 lens; };
struct Output {float4 clip:SV_Position;float2 uv:TEXCOORD0;};
Output fullscreen(uint id:SV_VertexID) {
    Output o;
    o.uv=float2((id<<1)&2,id&2);
    o.clip=float4(o.uv*float2(2,-2)+float2(-1,1),.5,1);
    return o;
}
float luminance(float3 p){return dot(p,float3(.299,.587,.114));}
float linear_depth(float z){return lens.x*lens.y/(lens.y-z*(lens.y-lens.x));}
float3 view_point(float2 uv) {
    float z=depths.SampleLevel(depth_clamp,uv,0);
    float distance=linear_depth(z);
    return float3((2*uv.x-1)*lens.z,(1-2*uv.y)*lens.w,1)*distance;
}
float contact(float2 uv,float3 p,float3 n,float2 dir,float radius) {
    float2 step_uv=radius*dir/(2*p.z*lens.zw);
    float3 to_sample=view_point(uv+step_uv)-p;
    float ds=dot(to_sample,to_sample);
    float facing=dot(to_sample,n)*rsqrt(max(.00001,ds));
    return max(0.,facing-.10)*saturate(1-ds/(radius*radius*4));
}
float wash_weight(float3 delta, float2 uv, float z) {
    float diff=dot(delta*delta,float3(.30,.53,.17));
    float neighbor=linear_depth(depths.SampleLevel(depth_clamp,uv,0));
    // A dark-haired figure against a similarly coloured stall may have no luminance edge.
    float thickness=max(.025,z*.012);
    return (1-smoothstep(thickness,thickness*2,abs(neighbor-z)))*rcp(1+diff*400);
}
float3 watercolor(float3 lit,float3 centre,float2 u,float2 pixel_size,float scale,float z,float coverage) {
    float2 unit=pixel_size*scale;
    float3 grain=paper.SampleLevel(paper_repeat,u/(pixel_size*scale*428),0).rgb-.5;
    float2 spread=unit*1.8;
    float3 left=frame.SampleLevel(linear_clamp,u-float2(spread.x,0),0).rgb;
    float3 right=frame.SampleLevel(linear_clamp,u+float2(spread.x,0),0).rgb;
    float3 top=frame.SampleLevel(linear_clamp,u-float2(0,spread.y),0).rgb;
    float3 bottom=frame.SampleLevel(linear_clamp,u+float2(0,spread.y),0).rgb;
    float4 w=float4(wash_weight(left-centre,u-float2(spread.x,0),z),wash_weight(right-centre,u+float2(spread.x,0),z),
                    wash_weight(top-centre,u-float2(0,spread.y),z),wash_weight(bottom-centre,u+float2(0,spread.y),z));
    float3 average=(left*w.x+right*w.y+top*w.z+bottom*w.w+centre)/(1+dot(w,1));
    float3 c=saturate(lit+(average-centre)*.52*coverage);
    float y=luminance(c);
    // The same warm paper shows through highlights, with cool pigment in deeper washes.
    float3 paper_white=float3(1,.977,.929);
    c=lerp(c,c*float3(.959,.979,1.005),.70*(1-smoothstep(.13,.67,y)));
    c=lerp(c,paper_white,.018+.052*smoothstep(.49,.94,y));
    float texture=grain.r*.029+grain.g*.010+grain.b*.009;
    c+=texture*(.42+.58*sin(saturate(y)*3.14159));
    return saturate(c);
}
float4 finish(Output s):SV_Target0 {
    float2 d=pixel.xy,u=s.uv;
    float4 scene=frame.SampleLevel(linear_clamp,u,0);
    float3 c=scene.rgb;
    float3 source=c;
    float a=luminance(frame.SampleLevel(linear_clamp,u-d,0).rgb);
    float b=luminance(frame.SampleLevel(linear_clamp,u+float2(d.x,-d.y),0).rgb);
    float e=luminance(frame.SampleLevel(linear_clamp,u+float2(-d.x,d.y),0).rgb);
    float f=luminance(frame.SampleLevel(linear_clamp,u+d,0).rgb);
    float lo=min(luminance(c),min(min(a,b),min(e,f))), hi=max(luminance(c),max(max(a,b),max(e,f)));
    if(hi-lo>max(.035,hi*.105)){
        float2 axis=float2(-(a+b-e-f),a+e-b-f);
        axis=clamp(axis/(min(abs(axis.x),abs(axis.y))+max((a+b+e+f)*.026,.013)),-5,5)*d;
        float3 inner=.5*(frame.SampleLevel(linear_clamp,u-axis/6,0).rgb+frame.SampleLevel(linear_clamp,u+axis/6,0).rgb);
        float3 outer=.5*inner+.25*(frame.SampleLevel(linear_clamp,u-axis*.5,0).rgb+frame.SampleLevel(linear_clamp,u+axis*.5,0).rgb);
        float y=luminance(outer);
        c=lerp(c,(y<lo||y>hi)?inner:outer,lerp(.45,.86,scene.a));
    }
    float3 p=view_point(u);
    float3 n=cross(ddx(p),ddy(p));
    n*=rsqrt(max(dot(n,n),1e-15));
    if(dot(n,p)>0)n=-n;
    if(p.z<38){
        float ao=contact(u,p,n,float2(.80,.60),.18)+contact(u,p,n,float2(-.80,-.60),.18)
                +contact(u,p,n,float2(-.60,.80),.32)+contact(u,p,n,float2(.60,-.80),.32);
        // A short, opposing pair binds timber feet and shoes to stone. Fade it before its radius
        // goes subpixel so distant mortar and garment folds do not flutter.
        if(p.z<14)ao+=.84*saturate((14-p.z)*.23)*(contact(u,p,n,float2(1,0),.063)
                           +contact(u,p,n,float2(-1,0),.063));
        c*=1-min(.26,ao*.15)*float3(1.,.90,.68)*saturate((38-p.z)*.15);
    }
    c=saturate((c-.45)*1.035+.45);
    if(pixel.z>.5)c=watercolor(c,source,u,d,pixel.w,p.z,scene.a);
    return float4(c,1);
}
