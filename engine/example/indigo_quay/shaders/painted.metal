#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_Paint
{
    float4 eye_and_role;
    float4 shadow_and_quality;
};

struct painted_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct painted_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float4 in_var_TEXCOORD1 [[user(locn1)]];
    float3 in_var_TEXCOORD2 [[user(locn2)]];
    float3 in_var_TEXCOORD3 [[user(locn3)]];
    float3 in_var_TEXCOORD4 [[user(locn4)]];
    float4 in_var_TEXCOORD5 [[user(locn5)]];
    float2 in_var_TEXCOORD6 [[user(locn6)]];
};

fragment painted_out painted(painted_in in [[stage_in]], constant type_Paint& Paint [[buffer(1)]], texture2d<float> albedo [[texture(0)]], texture2d<float> shadow_map [[texture(1)]], texture2d<float> stone [[texture(2)]], texture2d<float> stone_relief [[texture(3)]], sampler albedoSmplr [[sampler(0)]], sampler shadow_mapSmplr [[sampler(1)]], sampler stoneSmplr [[sampler(2)]], sampler stone_reliefSmplr [[sampler(3)]])
{
    painted_out out = {};
    float4 _186 = albedo.sample(albedoSmplr, in.in_var_TEXCOORD0);
    if (((_186.w * in.in_var_TEXCOORD1.w) - in.in_var_TEXCOORD6.x) < 0.0)
    {
        discard_fragment();
    }
    bool _199 = Paint.eye_and_role.w == 1.0;
    bool _200 = Paint.eye_and_role.w == 2.0;
    bool _202 = Paint.eye_and_role.w == 6.0;
    float3 _206 = fast::normalize(in.in_var_TEXCOORD3 + float3(9.999999717180685365747194737196e-10));
    float3 _208 = fast::normalize(in.in_var_TEXCOORD5.xyz);
    float3 _209 = _186.xyz;
    float3 _211 = _209 * in.in_var_TEXCOORD1.xyz;
    float _212 = dot(_206, _208);
    float _216;
    if (_202)
    {
        _216 = abs(_212);
    }
    else
    {
        _216 = _212;
    }
    float _217 = fast::clamp(_216, 0.0, 1.0);
    float _355;
    do
    {
        bool _229;
        if ((isunordered(Paint.shadow_and_quality.z, 0.5) || Paint.shadow_and_quality.z >= 0.5))
        {
            _229 = any(abs(in.in_var_TEXCOORD4.xy) >= float2(1.0));
        }
        else
        {
            _229 = true;
        }
        bool _236;
        if (!_229)
        {
            _236 = in.in_var_TEXCOORD4.z <= 0.0;
        }
        else
        {
            _236 = true;
        }
        bool _243;
        if (!_236)
        {
            _243 = in.in_var_TEXCOORD4.z >= 1.0;
        }
        else
        {
            _243 = true;
        }
        if (_243)
        {
            _355 = 1.0;
            break;
        }
        float2 _248 = (in.in_var_TEXCOORD4.xy * float2(0.5, -0.5)) + float2(0.5);
        float _261 = in.in_var_TEXCOORD4.z - (0.00011999999696854501962661743164062 + precise::min(0.0008500000112690031528472900390625, (sqrt(fast::clamp(1.0 - (_217 * _217), 0.0, 1.0)) * Paint.shadow_and_quality.x) * 1.10000002384185791015625));
        float2 _264 = (_248 / float2(Paint.shadow_and_quality.x)) - float2(0.5);
        float2 _265 = fract(_264);
        float2 _268 = (floor(_264) + float2(0.5)) * Paint.shadow_and_quality.x;
        float2 _270 = float2(0.0, Paint.shadow_and_quality.x);
        float2 _276 = _268 + float2(Paint.shadow_and_quality.x, 0.0);
        float _282 = _265.x;
        float _298 = mix(mix(step(_261, dot(shadow_map.sample(shadow_mapSmplr, _268, level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))), step(_261, dot(shadow_map.sample(shadow_mapSmplr, _276, level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))), _282), mix(step(_261, dot(shadow_map.sample(shadow_mapSmplr, (_268 + _270), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))), step(_261, dot(shadow_map.sample(shadow_mapSmplr, (_276 + _270), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))), _282), _265.y);
        bool _305;
        if (Paint.shadow_and_quality.y > 0.5)
        {
            _305 = _298 > 0.001000000047497451305389404296875;
        }
        else
        {
            _305 = false;
        }
        bool _309;
        if (_305)
        {
            _309 = _298 < 0.999000012874603271484375;
        }
        else
        {
            _309 = false;
        }
        float _345;
        if (_309)
        {
            _345 = mix(_298, (((step(_261, dot(shadow_map.sample(shadow_mapSmplr, (_248 + (float2(-1.4500000476837158203125, -0.550000011920928955078125) * Paint.shadow_and_quality.x)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))) + step(_261, dot(shadow_map.sample(shadow_mapSmplr, (_248 + (float2(0.550000011920928955078125, -1.4500000476837158203125) * Paint.shadow_and_quality.x)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + step(_261, dot(shadow_map.sample(shadow_mapSmplr, (_248 + (float2(1.4500000476837158203125, 0.550000011920928955078125) * Paint.shadow_and_quality.x)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + step(_261, dot(shadow_map.sample(shadow_mapSmplr, (_248 + (float2(-0.550000011920928955078125, 1.4500000476837158203125) * Paint.shadow_and_quality.x)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) * 0.25, 0.4000000059604644775390625);
        }
        else
        {
            _345 = _298;
        }
        _355 = mix(_345, 1.0, smoothstep(0.920000016689300537109375, 0.99500000476837158203125, precise::max(abs(in.in_var_TEXCOORD4.x), abs(in.in_var_TEXCOORD4.y))));
        break;
    } while(false);
    float2 _356 = in.in_var_TEXCOORD0 * 4.0;
    float2 _357 = floor(_356);
    float2 _358 = fract(_356);
    bool _363;
    if (Paint.eye_and_role.w == 7.0)
    {
        _363 = _357.x == 0.0;
    }
    else
    {
        _363 = false;
    }
    bool _368;
    if (_363)
    {
        _368 = _357.y == 3.0;
    }
    else
    {
        _368 = false;
    }
    bool _373;
    if (_368)
    {
        _373 = _358.x > 0.5;
    }
    else
    {
        _373 = false;
    }
    bool _378;
    if (_373)
    {
        _378 = _358.y < 0.5;
    }
    else
    {
        _378 = false;
    }
    float3 _441;
    float _442;
    if (_378)
    {
        float2 _413 = (stone_relief.sample(stone_reliefSmplr, (in.in_var_TEXCOORD2.xz * 0.7799999713897705078125)).xy * 2.0) - float2(1.0);
        float _414 = _206.y;
        float _415 = smoothstep(0.62000000476837158203125, 0.9700000286102294921875, _414);
        float3 _431 = mix(_211, ((stone.sample(stoneSmplr, fast::clamp((in.in_var_TEXCOORD2.xz + float2(12.0)) * float2(0.0416666679084300994873046875, 0.0076923076994717121124267578125), float2(0.0), float2(1.0))).xyz * float3(0.986000001430511474609375, 0.92299997806549072265625, 1.07799994945526123046875)) * mix(float3(1.0), fast::clamp(_209 * float3(1.111111164093017578125, 1.2345678806304931640625, 1.515151500701904296875), float3(0.64999997615814208984375), float3(1.2999999523162841796875)), float3(0.300000011920928955078125))) * mix(float3(1.0), in.in_var_TEXCOORD1.xyz, float3(0.4799999892711639404296875)), float3(_415));
        _441 = mix(_431, _431 * float3(0.660000026226043701171875, 0.730000019073486328125, 0.930000007152557373046875), float3(0.680000007152557373046875 * (fast::clamp((0.9700000286102294921875 - _414) * 2.099999904632568359375, 0.0, 1.0) * smoothstep(-0.25, 1.25, (sin((in.in_var_TEXCOORD2.x * 1.33000004291534423828125) + (in.in_var_TEXCOORD2.z * 0.37000000476837158203125)) + sin((in.in_var_TEXCOORD2.z * 1.61000001430511474609375) - (in.in_var_TEXCOORD2.x * 0.5099999904632568359375))) + (0.4000000059604644775390625 * sin((in.in_var_TEXCOORD2.x * 3.900000095367431640625) + (in.in_var_TEXCOORD2.z * 2.2000000476837158203125)))))));
        _442 = dot(fast::normalize(_206 + ((float3(_413.x, 0.0, _413.y) * _415) * 0.17000000178813934326171875)), _208);
    }
    else
    {
        _441 = _211;
        _442 = _216;
    }
    float _445 = fast::clamp((_442 * 0.5) + 0.5, 0.0, 1.0);
    float _454;
    if (_199)
    {
        _454 = mix(0.5, 1.0, smoothstep(0.07999999821186065673828125, 0.86000001430511474609375, _445)) * _355;
    }
    else
    {
        _454 = mix(0.2599999904632568359375, 0.9900000095367431640625, smoothstep(0.100000001490116119384765625, 0.910000026226043701171875, _445)) * _355;
    }
    float _455 = dot(_441, float3(0.2599999904632568359375, 0.60000002384185791015625, 0.14000000059604644775390625));
    float3 _459 = float3(fast::clamp(in.in_var_TEXCOORD5.w, 0.0, 1.0));
    float3 _470 = mix(_441 * mix(float3(0.3400000035762786865234375, 0.4000000059604644775390625, 0.62999999523162841796875), float3(0.730000019073486328125, 0.7599999904632568359375, 0.910000026226043701171875), _459), mix(float3(0.4199999868869781494140625, 0.4699999988079071044921875, 0.709999978542327880859375), float3(0.589999973773956298828125, 0.62999999523162841796875, 0.790000021457672119140625), _459) * (0.23999999463558197021484375 + (0.7200000286102294921875 * _455)), float3(0.23999999463558197021484375 + (0.23000000417232513427734375 * smoothstep(0.3400000035762786865234375, 0.829999983310699462890625, _455))));
    float3 _475;
    if (_199)
    {
        _475 = mix(_470, _441 * float3(0.87999999523162841796875, 0.790000021457672119140625, 0.87999999523162841796875), float3(0.4600000083446502685546875));
    }
    else
    {
        _475 = _470;
    }
    float3 _480 = float3(_454);
    float3 _481 = mix(_475, (_441 * float3(1.08000004291534423828125, 1.03999996185302734375, 0.986000001430511474609375)) + (float3(0.02899999916553497314453125, 0.02300000004470348358154296875, 0.01400000043213367462158203125) * smoothstep(0.17000000178813934326171875, 0.7200000286102294921875, _455)), _480);
    float3 _485 = Paint.eye_and_role.xyz - in.in_var_TEXCOORD2;
    float _486 = dot(_485, _485);
    float3 _514;
    if ((!_200) ? (Paint.eye_and_role.w == 3.0) : true)
    {
        float _497 = fast::clamp(dot(_206, fast::normalize((_485 * rsqrt(precise::max(9.9999997473787516355514526367188e-05, _486))) + _208)), 0.0, 1.0);
        float _508;
        if (_200)
        {
            _508 = (smoothstep(0.7400000095367431640625, 0.819999992847442626953125, _497) * (1.0 - smoothstep(0.86000001430511474609375, 0.939999997615814208984375, _497))) * 0.0350000001490116119384765625;
        }
        else
        {
            _508 = smoothstep(0.87999999523162841796875, 0.9900000095367431640625, _497) * 0.1599999964237213134765625;
        }
        _514 = _481 + ((float3(0.7599999904632568359375, 0.819999992847442626953125, 1.0) * _508) * (0.449999988079071044921875 + (0.550000011920928955078125 * _355)));
    }
    else
    {
        _514 = _481;
    }
    float3 _519;
    if (Paint.eye_and_role.w == 8.0)
    {
        _519 = mix(_441, _514, float3(0.680000007152557373046875));
    }
    else
    {
        _519 = _514;
    }
    bool _546;
    if (Paint.eye_and_role.w == 5.0)
    {
        float _527 = _357.y;
        bool _545;
        if (_527 != 2.0)
        {
            bool _536;
            if (_357.x == 0.0)
            {
                _536 = _527 == 3.0;
            }
            else
            {
                _536 = false;
            }
            bool _544;
            if (_536)
            {
                _544 = fract(in.in_var_TEXCOORD0.y * 4.0) > 0.5;
            }
            else
            {
                _544 = false;
            }
            _545 = _544;
        }
        else
        {
            _545 = true;
        }
        _546 = _545;
    }
    else
    {
        _546 = false;
    }
    float _562;
    if (Paint.eye_and_role.w < 5.0)
    {
        bool _555;
        if (!_199)
        {
            _555 = Paint.eye_and_role.w == 4.0;
        }
        else
        {
            _555 = true;
        }
        _562 = _555 ? 0.0599999986588954925537109375 : 0.25;
    }
    else
    {
        float _561;
        if (_546)
        {
            _561 = 0.119999997317790985107421875;
        }
        else
        {
            _561 = _202 ? 0.430000007152557373046875 : 0.86000001430511474609375;
        }
        _562 = _561;
    }
    out.out_var_SV_Target0 = float4(fast::clamp(mix(_519, mix(float3(0.7599999904632568359375, 0.769999980926513671875, 0.800000011920928955078125), float3(0.910000026226043701171875, 0.85000002384185791015625, 0.730000019073486328125), _480), float3(smoothstep(210.0, 7200.0, _486) * 0.4799999892711639404296875)), float3(0.0), float3(1.0)), _562);
    return out;
}

