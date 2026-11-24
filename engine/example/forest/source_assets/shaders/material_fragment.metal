#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct material_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct material_fragment_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float3 in_var_TEXCOORD1 [[user(locn1)]];
    float3 in_var_TEXCOORD2 [[user(locn2)]];
    float3 in_var_TEXCOORD3 [[user(locn3)]];
    float3 in_var_TEXCOORD4 [[user(locn4)]];
    float4 in_var_TEXCOORD5 [[user(locn5), flat]];
    float2 in_var_TEXCOORD6 [[user(locn6), flat]];
};

fragment material_fragment_out material_fragment(material_fragment_in in [[stage_in]], texture2d<float> albedo [[texture(0)]], texture2d<float> light_depth [[texture(1)]], texture2d<float> detail_tex [[texture(2)]], texture2d<float> moss_color [[texture(3)]], texture2d<float> moss_detail [[texture(4)]], sampler albedoSmplr [[sampler(0)]], sampler light_depthSmplr [[sampler(1)]], sampler detail_texSmplr [[sampler(2)]], sampler moss_colorSmplr [[sampler(3)]], sampler moss_detailSmplr [[sampler(4)]])
{
    material_fragment_out out = {};
    float4 _503;
    do
    {
        float4 _124 = albedo.sample(albedoSmplr, in.in_var_TEXCOORD0);
        if (in.in_var_TEXCOORD6.x < 0.5)
        {
            _503 = float4(in.in_var_TEXCOORD1 * _124.xyz, 1.0);
            break;
        }
        if ((_124.w - 0.4199999868869781494140625) < 0.0)
        {
            discard_fragment();
        }
        bool _143;
        if (in.in_var_TEXCOORD6.x > 1.5)
        {
            _143 = in.in_var_TEXCOORD6.x < 2.5;
        }
        else
        {
            _143 = false;
        }
        float4 _146 = detail_tex.sample(detail_texSmplr, in.in_var_TEXCOORD0);
        float4 _170;
        float4 _171;
        float3 _172;
        if (in.in_var_TEXCOORD6.x > 2.5)
        {
            float2 _149 = in.in_var_TEXCOORD0 * 1.33333337306976318359375;
            float4 _151 = moss_detail.sample(moss_detailSmplr, _149);
            float _159 = smoothstep(0.20000000298023223876953125, 0.7799999713897705078125, in.in_var_TEXCOORD1.x + (0.23999999463558197021484375 * (_151.w - _146.w)));
            float3 _165 = mix(_124.xyz, moss_color.sample(moss_colorSmplr, _149).xyz, float3(_159));
            _170 = float4(_165.x, _165.y, _165.z, _124.w);
            _171 = mix(_146, _151, float4(_159));
            _172 = in.in_var_TEXCOORD1.yyy;
        }
        else
        {
            _170 = _124;
            _171 = _146;
            _172 = in.in_var_TEXCOORD1;
        }
        float3 _173 = fast::normalize(in.in_var_TEXCOORD2);
        bool _174 = !_143;
        float3 _240;
        if (_174)
        {
            float2 _180 = ((_171.xy * 255.0) - float2(128.0)) * float2(0.0078740157186985015869140625);
            float3 _239;
            do
            {
                float3 _183 = dfdx(in.in_var_TEXCOORD3);
                float3 _184 = -_183;
                float3 _185 = dfdy(in.in_var_TEXCOORD3);
                float3 _186 = -_185;
                float2 _187 = dfdx(in.in_var_TEXCOORD0);
                float2 _188 = dfdy(in.in_var_TEXCOORD0);
                float _189 = _187.x;
                float _190 = _188.y;
                float _192 = _187.y;
                float _193 = _188.x;
                float _195 = (_189 * _190) - (_192 * _193);
                float3 _198 = (_184 * _190) - (_186 * _192);
                float3 _201 = _198 - (_173 * dot(_198, _173));
                float _202 = abs(_195);
                bool _208;
                if ((isunordered(_202, 9.9999999600419720025001879548654e-13) || _202 >= 9.9999999600419720025001879548654e-13))
                {
                    _208 = dot(_201, _201) < 9.9999996826552253889678874634872e-21;
                }
                else
                {
                    _208 = true;
                }
                if (_208)
                {
                    _239 = _173;
                    break;
                }
                float _214 = float(int(sign(_195)));
                float3 _215 = fast::normalize(_201) * _214;
                float3 _220 = cross(_173, _215);
                _239 = fast::normalize(((_215 * _180.x) + ((_220 * float(-int(sign(dot(_220, ((_186 * _189) - (_184 * _193)) * _214))))) * _180.y)) + (_173 * sqrt(fast::clamp(1.0 - dot(_180, _180), 0.0, 1.0))));
                break;
            } while(false);
            _240 = _239;
        }
        else
        {
            _240 = _173;
        }
        float3 _242 = fast::normalize(in.in_var_TEXCOORD3);
        float _245 = dot(_240, in.in_var_TEXCOORD5.xyz);
        float _247 = length(in.in_var_TEXCOORD3);
        float _438;
        do
        {
            float2 _252 = (in.in_var_TEXCOORD4.xy * float2(0.5, -0.5)) + float2(0.5);
            float _253 = in.in_var_TEXCOORD5.w * 2.0;
            bool _264;
            if (!any(_252 < float2(_253)))
            {
                _264 = any(_252 > float2(1.0 - _253));
            }
            else
            {
                _264 = true;
            }
            bool _271;
            if (!_264)
            {
                _271 = in.in_var_TEXCOORD4.z <= 0.0;
            }
            else
            {
                _271 = true;
            }
            bool _278;
            if (!_271)
            {
                _278 = in.in_var_TEXCOORD4.z >= 1.0;
            }
            else
            {
                _278 = true;
            }
            if (_278)
            {
                _438 = 1.0;
                break;
            }
            float _287 = (in.in_var_TEXCOORD4.z - 0.00015000000712461769580841064453125) - (0.00038000001222826540470123291015625 * (1.0 - fast::clamp(abs(_245), 0.0, 1.0)));
            bool _291;
            if (_143)
            {
                _291 = _247 >= 9.0;
            }
            else
            {
                _291 = false;
            }
            bool _296;
            if (!_291)
            {
                _296 = _247 >= 42.0;
            }
            else
            {
                _296 = true;
            }
            if (_296)
            {
                _438 = step(_287, dot(light_depth.sample(light_depthSmplr, _252, level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)));
                break;
            }
            float2 _305 = _252 / float2(in.in_var_TEXCOORD5.w);
            float2 _306 = _305 - float2(0.5);
            bool _310;
            if (_174)
            {
                _310 = _247 >= 13.0;
            }
            else
            {
                _310 = true;
            }
            if (_310)
            {
                float4 _322 = step(float4(_287), ((light_depth.gather(light_depthSmplr, _252, int2(0), component::x) * 65280.0) + (light_depth.gather(light_depthSmplr, _252, int2(0), component::y) * 255.0)) * float4(1.525902189314365386962890625e-05));
                float2 _323 = fract(_306);
                float _326 = _323.x;
                _438 = mix(mix(_322.w, _322.z, _326), mix(_322.x, _322.y, _326), _323.y);
                break;
            }
            float2 _333 = floor(_305);
            float2 _334 = _306 - _333;
            float2 _335 = float2(0.5) - _334;
            float2 _337 = (_335 * 0.5) * _335;
            float2 _338 = float2(0.5) + _334;
            float2 _340 = (_338 * 0.5) * _338;
            float _341 = _337.x;
            float _343 = _340.x;
            float _344 = (1.0 - _341) - _343;
            float _345 = _337.y;
            float _347 = _340.y;
            float _348 = (1.0 - _345) - _347;
            float2 _350 = (_333 - float2(0.5)) * in.in_var_TEXCOORD5.w;
            float _427 = ((((((((_341 * _345) * step(_287, dot(light_depth.sample(light_depthSmplr, _350, level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + ((_344 * _345) * step(_287, dot(light_depth.sample(light_depthSmplr, (_350 + (float2(1.0, 0.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_343 * _345) * step(_287, dot(light_depth.sample(light_depthSmplr, (_350 + (float2(2.0, 0.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_341 * _348) * step(_287, dot(light_depth.sample(light_depthSmplr, (_350 + (float2(0.0, 1.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_344 * _348) * step(_287, dot(light_depth.sample(light_depthSmplr, (_350 + (float2(1.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_343 * _348) * step(_287, dot(light_depth.sample(light_depthSmplr, (_350 + (float2(2.0, 1.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_341 * _347) * step(_287, dot(light_depth.sample(light_depthSmplr, (_350 + (float2(0.0, 2.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_344 * _347) * step(_287, dot(light_depth.sample(light_depthSmplr, (_350 + (float2(1.0, 2.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))));
            _438 = _427 + ((_343 * _347) * step(_287, dot(light_depth.sample(light_depthSmplr, (_350 + (float2(2.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))));
            break;
        } while(false);
        float _452;
        if (_143)
        {
            _452 = fast::clamp((_245 + 0.2599999904632568359375) * 0.793650805950164794921875, 0.0, 1.0);
        }
        else
        {
            _452 = fast::clamp(_245, 0.0, 1.0);
        }
        float3 _455 = mix(float3(0.310000002384185791015625, 0.2800000011920928955078125, 0.23000000417232513427734375), float3(0.5299999713897705078125, 0.589999973773956298828125, 0.63999998569488525390625), float3(fast::clamp((_240.y * 0.5) + 0.5, 0.0, 1.0))) + (float3(1.190000057220458984375, 1.08000004291534423828125, 0.87999999523162841796875) * (_438 * _452));
        float3 _470;
        if (_143)
        {
            float _460 = fast::clamp(-dot(_242, in.in_var_TEXCOORD5.xyz), 0.0, 1.0);
            _470 = _455 + (float3(0.709999978542327880859375, 0.810000002384185791015625, 0.3400000035762786865234375) * ((_438 * (0.119999997317790985107421875 + ((0.62000000476837158203125 * _460) * _460))) * fast::clamp(0.449999988079071044921875 - _245, 0.0, 1.0)));
        }
        else
        {
            _470 = _455;
        }
        float3 _475 = powr(precise::max(float3(0.0), _170.xyz * _172), float3(2.2000000476837158203125)) * _470;
        float3 _496;
        if (_174)
        {
            float _479 = fast::clamp(_171.z, 0.2199999988079071044921875, 1.0);
            _496 = _475 + float3((((0.017999999225139617919921875 * (1.0 - (0.7400000095367431640625 * _479))) * powr(fast::clamp(dot(_240, fast::normalize(_242 + in.in_var_TEXCOORD5.xyz)), 0.0, 1.0), mix(90.0, 5.0, _479 * _479))) * _438) * fast::clamp(_245, 0.0, 1.0));
        }
        else
        {
            _496 = _475;
        }
        _503 = float4(powr(precise::max(float3(0.0), _496), float3(0.4545454680919647216796875)), 1.0);
        break;
    } while(false);
    out.out_var_SV_Target0 = _503;
    return out;
}

