// The meshes retain their painted UVs. Only fabric between supports and free hems can move.
float3 cloth_offset(float3 p,float2 uv,float3 origin,float kind,float seconds) {
    if(kind<.5) return 0;
    int2 cell=(int2)floor(uv*4);
    int chip=cell.x+4*cell.y;
    float phase=seconds*1.48+origin.z*.27+origin.x*.43;
    float wave=sin(phase+p.x*1.20+p.z*.76)+.33*sin(phase*1.83-p.x*.67);
    if(kind<1.5 && chip==13) {
        float roof=sin(3.14159265*saturate((p.z-.16)/3.12));
        float hem=saturate((2.87-p.y)/.30);
        return float3(.017*hem*wave,.034*roof*wave,.056*hem*wave);
    }
    if(kind<2.5 && kind>1.5 && chip==13) {
        float span=sin(3.14159265*saturate((p.x+7.70)/10.10));
        return float3(0,.071*span*wave,.032*span*wave);
    }
    if(kind>2.5 && (chip==8 || chip==10)) {
        float hem=pow(saturate((2.51-p.y)/1.52),1.6);
        return float3(.023*hem*wave,.006*hem*wave,.085*hem*wave);
    }
    return 0;
}
