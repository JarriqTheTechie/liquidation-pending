#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct water_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct water_fragment_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float3 in_var_TEXCOORD1 [[user(locn1)]];
    float3 in_var_TEXCOORD2 [[user(locn2)]];
    float3 in_var_TEXCOORD3 [[user(locn3)]];
    float3 in_var_TEXCOORD4 [[user(locn4)]];
    float4 in_var_TEXCOORD5 [[user(locn5), flat]];
    float4 in_var_TEXCOORD8 [[user(locn7), flat]];
    float2 in_var_TEXCOORD9 [[user(locn8)]];
    float3 in_var_TEXCOORD12 [[user(locn9), flat]];
    float4 in_var_TEXCOORD7 [[user(locn10)]];
    float2 in_var_TEXCOORD10 [[user(locn11)]];
    float in_var_TEXCOORD11 [[user(locn12)]];
};

fragment water_fragment_out water_fragment(water_fragment_in in [[stage_in]], texture2d<float> albedo [[texture(0)]], texture2d<float> light_depth [[texture(1)]], texture2d<float> banks [[texture(2)]], texture2d<float> slopes [[texture(3)]], texture2d<float> gravel [[texture(4)]], sampler albedoSmplr [[sampler(0)]], sampler light_depthSmplr [[sampler(1)]], sampler banksSmplr [[sampler(2)]], sampler slopesSmplr [[sampler(3)]], sampler gravelSmplr [[sampler(4)]])
{
    water_fragment_out out = {};
    float _207 = precise::max(0.001000000047497451305389404296875, length(in.in_var_TEXCOORD3));
    float3 _209 = in.in_var_TEXCOORD3 / float3(_207);
    float _213 = in.in_var_TEXCOORD2.y * 0.0009765625;
    float2 _214 = in.in_var_TEXCOORD2.xz * float2(0.125);
    float4 _218 = slopes.sample(slopesSmplr, (_214 + (float2(-11.0, 5.0) * _213)));
    float2 _221 = (_218.xy * 2.0) - float2(1.0);
    float _222 = _214.x;
    float _223 = _214.y;
    float4 _233 = slopes.sample(slopesSmplr, (((float2(_222 + _223, _223 - _222) * 3.0) + (_221 * 0.064999997615814208984375)) + (float2(-23.0, -39.0) * _213)));
    float2 _236 = (_233.xy * 2.0) - float2(1.0);
    float4 _243 = slopes.sample(slopesSmplr, (((_214 * 9.0) + (_236 * 0.09399999678134918212890625)) + (float2(71.0, -42.0) * _213)));
    float2 _246 = (_243.xy * 2.0) - float2(1.0);
    float2 _279;
    if (in.in_var_TEXCOORD1.y > 0.0199999995529651641845703125)
    {
        float _253 = fract(in.in_var_TEXCOORD2.y * 0.25);
        float2 _256 = in.in_var_TEXCOORD0 * 0.829999983310699462890625;
        float2 _259 = (_214 * 6.0) + (_221 * 0.03599999845027923583984375);
        _279 = mix(_246, (mix(slopes.sample(slopesSmplr, (_259 - (_256 * _253))).xy, slopes.sample(slopesSmplr, (_259 - (_256 * fract(_253 + 0.5)))).xy, float2(abs((2.0 * _253) - 1.0))) * 2.0) - float2(1.0), float2(in.in_var_TEXCOORD1.y));
    }
    else
    {
        _279 = _246;
    }
    float _281 = _236.x;
    float _282 = _236.y;
    float2 _299 = (((_221 * 0.054999999701976776123046875) + (float2(_281 - _282, _281 + _282) * 0.02700000070035457611083984375)) + ((_279 * 0.01400000043213367462158203125) * (1.0 - smoothstep(12.0, 45.0, _207)))) + ((in.in_var_TEXCOORD0 * ((0.0240000002086162567138671875 * _281) + (0.01600000075995922088623046875 * _279.y))) * in.in_var_TEXCOORD1.y);
    bool _306;
    if (in.in_var_TEXCOORD8.y > 0.0199999995529651641845703125)
    {
        _306 = _207 < 23.0;
    }
    else
    {
        _306 = false;
    }
    float2 _417;
    if (_306)
    {
        float2 _309 = in.in_var_TEXCOORD2.xz * 2.0;
        float3 _316 = fract(fract(floor(_309) * float2(0.00390625)).xyx * float3(853.70001220703125, 499.100006103515625, 997.29998779296875));
        float3 _322 = fract(((_316 + _316.yzx) * _316.zxy) * 19.1900005340576171875);
        float2 _327 = fract(_309) - (float2(0.319999992847442626953125) + (_322.xy * 0.36000001430511474609375));
        float _328 = length(_327);
        float _331 = fract((in.in_var_TEXCOORD2.y * 1.3076171875) + _322.z);
        float _333 = _322.x;
        float _337 = (_328 - 0.01200000010430812835693359375) - (_331 * (0.189999997615814208984375 + (0.0900000035762786865234375 * _333)));
        float2 _360 = (in.in_var_TEXCOORD2.zx * 1.5) + float2(0.38999998569488525390625);
        float3 _367 = fract(fract(floor(_360) * float2(0.00390625)).xyx * float3(853.70001220703125, 499.100006103515625, 997.29998779296875));
        float3 _373 = fract(((_367 + _367.yzx) * _367.zxy) * 19.1900005340576171875);
        float2 _378 = fract(_360) - (float2(0.319999992847442626953125) + (_373.xy * 0.36000001430511474609375));
        float _379 = length(_378);
        float _382 = fract((in.in_var_TEXCOORD2.y * 1.0654296875) + _373.z);
        float _384 = _373.x;
        float _388 = (_379 - 0.01200000010430812835693359375) - (_382 * (0.189999997615814208984375 + (0.0900000035762786865234375 * _384)));
        _417 = _299 + ((((((((_327 / float2(precise::max(_328, 0.02500000037252902984619140625))) * (cos(_337 * 60.810810089111328125) * exp2((_337 * _337) * (-314.097900390625)))) * (1.0 - _331)) * (0.550000011920928955078125 + (0.449999988079071044921875 * _322.y))) * smoothstep(_333 - 0.2199999988079071044921875, _333 + 0.119999997317790985107421875, in.in_var_TEXCOORD8.y)) + ((((((_378 / float2(precise::max(_379, 0.02500000037252902984619140625))) * (cos(_388 * 60.810810089111328125) * exp2((_388 * _388) * (-314.097900390625)))) * (1.0 - _382)) * (0.550000011920928955078125 + (0.449999988079071044921875 * _373.y))) * smoothstep(_384 - 0.2199999988079071044921875, _384 + 0.119999997317790985107421875, in.in_var_TEXCOORD8.y)).yx * 0.63999998569488525390625)) * 0.17000000178813934326171875) * (1.0 - smoothstep(6.0, 23.0, _207)));
    }
    else
    {
        _417 = _299;
    }
    float3 _423 = fast::normalize(float3(-_417.x, 1.0, -_417.y));
    float3 _425 = reflect(-_209, _423);
    float _431 = _425.y;
    float _439 = fast::clamp(dot(_425, in.in_var_TEXCOORD5.xyz), 0.0, 1.0);
    float3 _442 = albedo.sample(albedoSmplr, float2(0.5 + (precise::atan2(_425.x, _425.z) * 0.15915493667125701904296875), 0.5 - (asin(fast::clamp(_431, -1.0, 1.0)) * 0.31830990314483642578125)), level(0.0)).xyz;
    float _443 = fast::clamp(_431, 0.0, 1.0);
    float _447 = _439 * _439;
    float3 _451 = float3(in.in_var_TEXCOORD8.x);
    float3 _452 = mix(mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_447 * _447)), float3(0.60000002384185791015625, 0.660000026226043701171875, 0.680000007152557373046875), _451);
    float3 _469 = mix(mix(_442, mix(_452, float3(0.36000001430511474609375, 0.4199999868869781494140625, 0.4699999988079071044921875), float3(sqrt(_443))) * (0.910000026226043701171875 + (0.119999997317790985107421875 * dot(_442, float3(0.23999999463558197021484375, 0.589999973773956298828125, 0.17000000178813934326171875)))), _451), _452, float3((1.0 - smoothstep(0.0, 0.23999999463558197021484375, _443)) * (0.119999997317790985107421875 + (0.75 * precise::max(in.in_var_TEXCOORD8.x, in.in_var_TEXCOORD8.w)))));
    float2 _481 = (((in.in_var_TEXCOORD7.xy / float2(precise::max(in.in_var_TEXCOORD7.w, 0.001000000047497451305389404296875))) * float2(0.5, -0.5)) + float2(0.5)) + ((_417 * float2(0.07500000298023223876953125, -0.14000000059604644775390625)) * smoothstep(0.60000002384185791015625, 6.0, _207));
    float _482 = _481.x;
    float _483 = _481.y;
    float4 _492 = banks.sample(banksSmplr, _481, level(0.0));
    float _505 = fast::clamp(in.in_var_TEXCOORD1.x, 0.0, 1.0);
    float _508 = fast::clamp(dot(_423, _209), 0.0, 1.0);
    float4 _514 = gravel.sample(gravelSmplr, (in.in_var_TEXCOORD10 + ((_417 * precise::min(_505 * 2.0, 0.75)) * 0.63999998569488525390625)));
    float _586;
    do
    {
        float2 _523 = (in.in_var_TEXCOORD4.xy * float2(0.5, -0.5)) + float2(0.5);
        float _524 = in.in_var_TEXCOORD5.w * 2.0;
        bool _535;
        if (!any(_523 < float2(_524)))
        {
            _535 = any(_523 > float2(1.0 - _524));
        }
        else
        {
            _535 = true;
        }
        bool _542;
        if (!_535)
        {
            _542 = in.in_var_TEXCOORD4.z <= 0.0;
        }
        else
        {
            _542 = true;
        }
        bool _549;
        if (!_542)
        {
            _549 = in.in_var_TEXCOORD4.z >= 1.0;
        }
        else
        {
            _549 = true;
        }
        if (_549)
        {
            _586 = 1.0;
            break;
        }
        float _554 = in.in_var_TEXCOORD4.z - 0.00015000000712461769580841064453125;
        if (precise::max(15.0, _207) >= 42.0)
        {
            _586 = step(_554, dot(light_depth.sample(light_depthSmplr, _523, level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)));
            break;
        }
        float4 _575 = step(float4(_554), ((light_depth.gather(light_depthSmplr, _523, int2(0), component::x) * 65280.0) + (light_depth.gather(light_depthSmplr, _523, int2(0), component::y) * 255.0)) * float4(1.525902189314365386962890625e-05));
        float2 _576 = fract((_523 / float2(in.in_var_TEXCOORD5.w)) - float2(0.5));
        float _579 = _576.x;
        _586 = mix(mix(_575.w, _575.z, _579), mix(_575.x, _575.y, _579), _576.y);
        break;
    } while(false);
    float _609 = 1.0 - in.in_var_TEXCOORD8.x;
    float3 _612 = mix(mix(float3(0.07500000298023223876953125, 0.189999997615814208984375, 0.16500000655651092529296875), _514.xyz * (float3(0.939999997615814208984375, 1.0, 0.930000007152557373046875) * (0.699999988079071044921875 + (0.20000000298023223876953125 * mix(_586, 1.0, in.in_var_TEXCOORD8.x)))), exp2((float3(4.900000095367431640625, 2.2000000476837158203125, 1.89999997615814208984375) * (_505 * (-2.0))) / float3(precise::max(0.4600000083446502685546875, _508)))), mix(_469, _492.xyz + (_469 * (1.0 - _492.w)), float3((fast::clamp(precise::min(precise::min(_482, _483), precise::min(1.0 - _482, 1.0 - _483)) * 22.0, 0.0, 1.0) * in.in_var_TEXCOORD11) * step(0.001000000047497451305389404296875, in.in_var_TEXCOORD7.w))), float3(0.02500000037252902984619140625 + (0.87999999523162841796875 * powr(1.0 - _508, 4.80000019073486328125)))) + (float3(1.0, 0.87000000476837158203125, 0.569999992847442626953125) * (((0.02999999932944774627685546875 + (0.23000000417232513427734375 * _586)) * powr(_439, 225.0)) * _609));
    float _615 = fast::clamp(-dot(_209, in.in_var_TEXCOORD5.xyz), 0.0, 1.0);
    float3 _664;
    do
    {
        if (in.in_var_TEXCOORD8.x < 0.0)
        {
            float _621 = _615 * _615;
            _664 = mix(_612, mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_621 * _621)), float3(0.20999999344348907470703125 * smoothstep(19.0, 125.0, _207)));
            break;
        }
        float _657 = _615 * _615;
        _664 = mix(mix(mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_657 * _657)), float3(0.60000002384185791015625, 0.660000026226043701171875, 0.680000007152557373046875), _451), _612, float3(exp2((-((((0.0008500000112690031528472900390625 + (((0.00038000001222826540470123291015625 * _609) * _615) * _615)) + (0.00209999992512166500091552734375 * in.in_var_TEXCOORD8.x)) + (0.00650000013411045074462890625 * in.in_var_TEXCOORD8.y)) + ((0.0390000008046627044677734375 * in.in_var_TEXCOORD8.w) * dot(exp2((-precise::max(float3(0.0), float3(in.in_var_TEXCOORD9.x, (in.in_var_TEXCOORD9.x + in.in_var_TEXCOORD9.y) * 0.5, in.in_var_TEXCOORD9.y))) * 0.1599999964237213134765625), float3(0.20000000298023223876953125, 0.60000002384185791015625, 0.20000000298023223876953125))))) * precise::max(0.0, _207 - 2.2000000476837158203125))));
        break;
    } while(false);
    float3 _784;
    do
    {
        float _667 = precise::min(_207, 40.0);
        float _681 = ((1.0 - smoothstep(0.3400000035762786865234375, 0.87000000476837158203125, in.in_var_TEXCOORD8.x)) * (1.0 - in.in_var_TEXCOORD8.y)) * (1.0 - smoothstep(1.0, 16.0, mix(in.in_var_TEXCOORD9.x, in.in_var_TEXCOORD9.y, (0.5 * _667) / _207)));
        float _684 = smoothstep(0.4799999892711639404296875, 0.839999973773956298828125, _615) * smoothstep(3.0, 13.0, _207);
        bool _690;
        if ((isunordered(in.in_var_TEXCOORD8.x, 0.0) || in.in_var_TEXCOORD8.x >= 0.0))
        {
            _690 = (_681 * _684) < 0.02500000037252902984619140625;
        }
        else
        {
            _690 = true;
        }
        if (_690)
        {
            _784 = _664;
            break;
        }
        float _693 = 1.25 - _615;
        float3 _699 = (in.in_var_TEXCOORD4 - in.in_var_TEXCOORD12) * (_667 / _207);
        float3 _701 = in.in_var_TEXCOORD12 + (_699 * 0.16666667163372039794921875);
        float3 _722 = in.in_var_TEXCOORD12 + (_699 * 0.5);
        float3 _744 = in.in_var_TEXCOORD12 + (_699 * 0.833333313465118408203125);
        float _775 = (precise::min(0.12999999523162841796875, _667 * ((0.0013999999500811100006103515625 + (0.00319999991916120052337646484375 * in.in_var_TEXCOORD8.w)) + (0.000899999984540045261383056640625 * in.in_var_TEXCOORD8.z))) * ((((fast::clamp((1.0 - precise::max(abs(_701.x), abs(_701.y))) * 15.0, 0.0, 1.0) * step(_701.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_701.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + (fast::clamp((1.0 - precise::max(abs(_722.x), abs(_722.y))) * 15.0, 0.0, 1.0) * step(_722.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_722.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + (fast::clamp((1.0 - precise::max(abs(_744.x), abs(_744.y))) * 15.0, 0.0, 1.0) * step(_744.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_744.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) * 0.3333333432674407958984375)) * ((0.125 * rsqrt(_693)) / _693);
        _784 = _664 + ((float3(1.0, 0.839999973773956298828125, 0.61000001430511474609375) * ((_775 * _681) * _684)) * (float3(1.0) - (fast::clamp(_664, float3(0.0), float3(1.0)) * 0.550000011920928955078125)));
        break;
    } while(false);
    out.out_var_SV_Target0 = float4(_784, 1.0);
    return out;
}

