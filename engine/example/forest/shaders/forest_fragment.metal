#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct forest_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct forest_fragment_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float3 in_var_TEXCOORD1 [[user(locn1)]];
    float3 in_var_TEXCOORD2 [[user(locn2)]];
    float3 in_var_TEXCOORD3 [[user(locn3)]];
    float3 in_var_TEXCOORD4 [[user(locn4)]];
    float4 in_var_TEXCOORD5 [[user(locn5), flat]];
    float2 in_var_TEXCOORD6 [[user(locn6), flat]];
    float4 in_var_TEXCOORD8 [[user(locn7), flat]];
    float2 in_var_TEXCOORD9 [[user(locn8)]];
    float3 in_var_TEXCOORD12 [[user(locn9), flat]];
};

fragment forest_fragment_out forest_fragment(forest_fragment_in in [[stage_in]], texture2d<float> albedo [[texture(0)]], texture2d<float> light_depth [[texture(1)]], sampler albedoSmplr [[sampler(0)]], sampler light_depthSmplr [[sampler(1)]])
{
    forest_fragment_out out = {};
    float4 _1333;
    do
    {
        float _208 = precise::max(length(in.in_var_TEXCOORD3), 0.001000000047497451305389404296875);
        float3 _210 = in.in_var_TEXCOORD3 / float3(_208);
        if (in.in_var_TEXCOORD6.x == (-2.0))
        {
            float _219 = fast::clamp(-dot(_210, in.in_var_TEXCOORD5.xyz), 0.0, 1.0);
            float _227 = _210.y;
            float3 _235 = albedo.sample(albedoSmplr, float2(0.5 + (precise::atan2(-_210.x, -_210.z) * 0.15915493667125701904296875), 0.5 + (asin(fast::clamp(_227, -1.0, 1.0)) * 0.31830990314483642578125)), level(0.0)).xyz;
            float _237 = fast::clamp(-_227, 0.0, 1.0);
            float _241 = _219 * _219;
            float3 _245 = float3(in.in_var_TEXCOORD8.x);
            float3 _246 = mix(mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_241 * _241)), float3(0.60000002384185791015625, 0.660000026226043701171875, 0.680000007152557373046875), _245);
            float3 _267 = mix(mix(mix(_235, mix(_246, float3(0.36000001430511474609375, 0.4199999868869781494140625, 0.4699999988079071044921875), float3(sqrt(_237))) * (0.910000026226043701171875 + (0.119999997317790985107421875 * dot(_235, float3(0.23999999463558197021484375, 0.589999973773956298828125, 0.17000000178813934326171875)))), _245), _246, float3((1.0 - smoothstep(0.0, 0.23999999463558197021484375, _237)) * (0.119999997317790985107421875 + (0.75 * precise::max(in.in_var_TEXCOORD8.x, in.in_var_TEXCOORD8.w))))), in.in_var_TEXCOORD1, float3(in.in_var_TEXCOORD0.x));
            float3 _389;
            do
            {
                float _270 = precise::min(_208, 40.0);
                float _286 = ((1.0 - smoothstep(0.3400000035762786865234375, 0.87000000476837158203125, in.in_var_TEXCOORD8.x)) * (1.0 - in.in_var_TEXCOORD8.y)) * (1.0 - smoothstep(1.0, 16.0, mix(in.in_var_TEXCOORD9.x, in.in_var_TEXCOORD9.y, (0.5 * _270) / _208)));
                float _289 = smoothstep(0.4799999892711639404296875, 0.839999973773956298828125, _219) * smoothstep(3.0, 13.0, _208);
                bool _295;
                if ((isunordered(in.in_var_TEXCOORD8.x, 0.0) || in.in_var_TEXCOORD8.x >= 0.0))
                {
                    _295 = (_286 * _289) < 0.02500000037252902984619140625;
                }
                else
                {
                    _295 = true;
                }
                if (_295)
                {
                    _389 = _267;
                    break;
                }
                float _298 = 1.25 - _219;
                float3 _304 = (in.in_var_TEXCOORD4 - in.in_var_TEXCOORD12) * (_270 / _208);
                float3 _306 = in.in_var_TEXCOORD12 + (_304 * 0.16666667163372039794921875);
                float3 _327 = in.in_var_TEXCOORD12 + (_304 * 0.5);
                float3 _349 = in.in_var_TEXCOORD12 + (_304 * 0.833333313465118408203125);
                float _380 = (precise::min(0.12999999523162841796875, _270 * ((0.0013999999500811100006103515625 + (0.00319999991916120052337646484375 * in.in_var_TEXCOORD8.w)) + (0.000899999984540045261383056640625 * in.in_var_TEXCOORD8.z))) * ((((fast::clamp((1.0 - precise::max(abs(_306.x), abs(_306.y))) * 15.0, 0.0, 1.0) * step(_306.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_306.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + (fast::clamp((1.0 - precise::max(abs(_327.x), abs(_327.y))) * 15.0, 0.0, 1.0) * step(_327.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_327.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + (fast::clamp((1.0 - precise::max(abs(_349.x), abs(_349.y))) * 15.0, 0.0, 1.0) * step(_349.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_349.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) * 0.3333333432674407958984375)) * ((0.125 * rsqrt(_298)) / _298);
                _389 = _267 + ((float3(1.0, 0.839999973773956298828125, 0.61000001430511474609375) * ((_380 * _286) * _289)) * (float3(1.0) - (fast::clamp(_267, float3(0.0), float3(1.0)) * 0.550000011920928955078125)));
                break;
            } while(false);
            _1333 = float4(_389, 1.0);
            break;
        }
        float4 _395 = albedo.sample(albedoSmplr, in.in_var_TEXCOORD0);
        float _396 = _395.w;
        if ((_396 - 0.5) < 0.0)
        {
            discard_fragment();
        }
        float3 _402 = in.in_var_TEXCOORD1 * _395.xyz;
        if (in.in_var_TEXCOORD6.x < 0.5)
        {
            bool _408 = in.in_var_TEXCOORD8.x < 0.0;
            if (_408)
            {
                _1333 = float4(_402, 1.0);
                break;
            }
            float _418 = fast::clamp(-dot(_210, in.in_var_TEXCOORD5.xyz), 0.0, 1.0);
            if (in.in_var_TEXCOORD6.x < (-0.5))
            {
                float _424 = fast::clamp(-_210.y, 0.0, 1.0);
                float _426 = _418 * _418;
                float3 _430 = float3(in.in_var_TEXCOORD8.x);
                float3 _431 = mix(mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_426 * _426)), float3(0.60000002384185791015625, 0.660000026226043701171875, 0.680000007152557373046875), _430);
                float3 _448 = mix(mix(_402, mix(_431, float3(0.36000001430511474609375, 0.4199999868869781494140625, 0.4699999988079071044921875), float3(sqrt(_424))) * (0.910000026226043701171875 + (0.119999997317790985107421875 * dot(_402, float3(0.23999999463558197021484375, 0.589999973773956298828125, 0.17000000178813934326171875)))), _430), _431, float3((1.0 - smoothstep(0.0, 0.23999999463558197021484375, _424)) * (0.119999997317790985107421875 + (0.75 * precise::max(in.in_var_TEXCOORD8.x, in.in_var_TEXCOORD8.w)))));
                float3 _570;
                do
                {
                    float _451 = precise::min(_208, 40.0);
                    float _467 = ((1.0 - smoothstep(0.3400000035762786865234375, 0.87000000476837158203125, in.in_var_TEXCOORD8.x)) * (1.0 - in.in_var_TEXCOORD8.y)) * (1.0 - smoothstep(1.0, 16.0, mix(in.in_var_TEXCOORD9.x, in.in_var_TEXCOORD9.y, (0.5 * _451) / _208)));
                    float _470 = smoothstep(0.4799999892711639404296875, 0.839999973773956298828125, _418) * smoothstep(3.0, 13.0, _208);
                    bool _476;
                    if ((isunordered(in.in_var_TEXCOORD8.x, 0.0) || in.in_var_TEXCOORD8.x >= 0.0))
                    {
                        _476 = (_467 * _470) < 0.02500000037252902984619140625;
                    }
                    else
                    {
                        _476 = true;
                    }
                    if (_476)
                    {
                        _570 = _448;
                        break;
                    }
                    float _479 = 1.25 - _418;
                    float3 _485 = (in.in_var_TEXCOORD4 - in.in_var_TEXCOORD12) * (_451 / _208);
                    float3 _487 = in.in_var_TEXCOORD12 + (_485 * 0.16666667163372039794921875);
                    float3 _508 = in.in_var_TEXCOORD12 + (_485 * 0.5);
                    float3 _530 = in.in_var_TEXCOORD12 + (_485 * 0.833333313465118408203125);
                    float _561 = (precise::min(0.12999999523162841796875, _451 * ((0.0013999999500811100006103515625 + (0.00319999991916120052337646484375 * in.in_var_TEXCOORD8.w)) + (0.000899999984540045261383056640625 * in.in_var_TEXCOORD8.z))) * ((((fast::clamp((1.0 - precise::max(abs(_487.x), abs(_487.y))) * 15.0, 0.0, 1.0) * step(_487.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_487.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + (fast::clamp((1.0 - precise::max(abs(_508.x), abs(_508.y))) * 15.0, 0.0, 1.0) * step(_508.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_508.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + (fast::clamp((1.0 - precise::max(abs(_530.x), abs(_530.y))) * 15.0, 0.0, 1.0) * step(_530.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_530.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) * 0.3333333432674407958984375)) * ((0.125 * rsqrt(_479)) / _479);
                    _570 = _448 + ((float3(1.0, 0.839999973773956298828125, 0.61000001430511474609375) * ((_561 * _467) * _470)) * (float3(1.0) - (fast::clamp(_448, float3(0.0), float3(1.0)) * 0.550000011920928955078125)));
                    break;
                } while(false);
                _1333 = float4(_570, 1.0);
                break;
            }
            float3 _577 = _402 * (1.0 - (0.20000000298023223876953125 * in.in_var_TEXCOORD8.x));
            float3 _631;
            do
            {
                if (_408)
                {
                    float _582 = _418 * _418;
                    _631 = mix(_577, mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_582 * _582)), float3(0.20999999344348907470703125 * smoothstep(19.0, 125.0, _208)));
                    break;
                }
                float _623 = _418 * _418;
                _631 = mix(mix(mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_623 * _623)), float3(0.60000002384185791015625, 0.660000026226043701171875, 0.680000007152557373046875), float3(in.in_var_TEXCOORD8.x)), _577, float3(exp2((-((((0.0008500000112690031528472900390625 + (((0.00038000001222826540470123291015625 * (1.0 - in.in_var_TEXCOORD8.x)) * _418) * _418)) + (0.00209999992512166500091552734375 * in.in_var_TEXCOORD8.x)) + (0.00650000013411045074462890625 * in.in_var_TEXCOORD8.y)) + ((0.0390000008046627044677734375 * in.in_var_TEXCOORD8.w) * dot(exp2((-precise::max(float3(0.0), float3(in.in_var_TEXCOORD9.x, (in.in_var_TEXCOORD9.x + in.in_var_TEXCOORD9.y) * 0.5, in.in_var_TEXCOORD9.y))) * 0.1599999964237213134765625), float3(0.20000000298023223876953125, 0.60000002384185791015625, 0.20000000298023223876953125))))) * precise::max(0.0, _208 - 2.2000000476837158203125))));
                break;
            } while(false);
            float3 _755;
            do
            {
                float _634 = precise::min(_208, 40.0);
                float _650 = ((1.0 - smoothstep(0.3400000035762786865234375, 0.87000000476837158203125, in.in_var_TEXCOORD8.x)) * (1.0 - in.in_var_TEXCOORD8.y)) * (1.0 - smoothstep(1.0, 16.0, mix(in.in_var_TEXCOORD9.x, in.in_var_TEXCOORD9.y, (0.5 * _634) / _208)));
                float _653 = smoothstep(0.4799999892711639404296875, 0.839999973773956298828125, _418) * smoothstep(3.0, 13.0, _208);
                bool _659;
                if ((isunordered(in.in_var_TEXCOORD8.x, 0.0) || in.in_var_TEXCOORD8.x >= 0.0))
                {
                    _659 = (_650 * _653) < 0.02500000037252902984619140625;
                }
                else
                {
                    _659 = true;
                }
                if (_659)
                {
                    _755 = _631;
                    break;
                }
                float _662 = 1.25 - _418;
                float3 _668 = (in.in_var_TEXCOORD4 - in.in_var_TEXCOORD12) * (_634 / _208);
                float3 _670 = in.in_var_TEXCOORD12 + (_668 * 0.16666667163372039794921875);
                float3 _691 = in.in_var_TEXCOORD12 + (_668 * 0.5);
                float3 _713 = in.in_var_TEXCOORD12 + (_668 * 0.833333313465118408203125);
                float _746 = (precise::min(0.12999999523162841796875, _634 * ((0.0013999999500811100006103515625 + (0.00319999991916120052337646484375 * in.in_var_TEXCOORD8.w)) + (0.000899999984540045261383056640625 * in.in_var_TEXCOORD8.z))) * ((((fast::clamp((1.0 - precise::max(abs(_670.x), abs(_670.y))) * 15.0, 0.0, 1.0) * step(_670.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_670.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + (fast::clamp((1.0 - precise::max(abs(_691.x), abs(_691.y))) * 15.0, 0.0, 1.0) * step(_691.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_691.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + (fast::clamp((1.0 - precise::max(abs(_713.x), abs(_713.y))) * 15.0, 0.0, 1.0) * step(_713.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_713.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) * 0.3333333432674407958984375)) * ((0.125 * rsqrt(_662)) / _662);
                _755 = _631 + ((float3(1.0, 0.839999973773956298828125, 0.61000001430511474609375) * ((_746 * _650) * _653)) * (float3(1.0) - (fast::clamp(_631, float3(0.0), float3(1.0)) * 0.550000011920928955078125)));
                break;
            } while(false);
            _1333 = float4(_755, 1.0);
            break;
        }
        float3 _762 = fast::normalize(in.in_var_TEXCOORD2 + float3(0.0, 1.0000000116860974230803549289703e-07, 0.0));
        bool _768;
        if (in.in_var_TEXCOORD6.x > 1.5)
        {
            _768 = in.in_var_TEXCOORD6.x < 2.5;
        }
        else
        {
            _768 = false;
        }
        bool _774;
        if (_768)
        {
            _774 = in.in_var_TEXCOORD0.y < 0.3333333432674407958984375;
        }
        else
        {
            _774 = false;
        }
        bool _780;
        if (_774)
        {
            _780 = in.in_var_TEXCOORD0.x < 0.666666686534881591796875;
        }
        else
        {
            _780 = false;
        }
        bool _802;
        if ((isunordered(in.in_var_TEXCOORD6.x, 4.5) || in.in_var_TEXCOORD6.x <= 4.5))
        {
            bool _789;
            if (_768)
            {
                _789 = in.in_var_TEXCOORD0.y >= 0.3333333432674407958984375;
            }
            else
            {
                _789 = false;
            }
            bool _801;
            if (_789)
            {
                bool _800;
                if ((isunordered(in.in_var_TEXCOORD0.y, 0.666666686534881591796875) || in.in_var_TEXCOORD0.y >= 0.666666686534881591796875))
                {
                    _800 = in.in_var_TEXCOORD0.x < 0.666666686534881591796875;
                }
                else
                {
                    _800 = true;
                }
                _801 = _800;
            }
            else
            {
                _801 = false;
            }
            _802 = _801;
        }
        else
        {
            _802 = true;
        }
        float _997;
        do
        {
            float2 _810 = (in.in_var_TEXCOORD4.xy * float2(0.5, -0.5)) + float2(0.5);
            float _811 = in.in_var_TEXCOORD5.w * 2.0;
            bool _822;
            if (!any(_810 < float2(_811)))
            {
                _822 = any(_810 > float2(1.0 - _811));
            }
            else
            {
                _822 = true;
            }
            bool _829;
            if (!_822)
            {
                _829 = in.in_var_TEXCOORD4.z <= 0.0;
            }
            else
            {
                _829 = true;
            }
            bool _836;
            if (!_829)
            {
                _836 = in.in_var_TEXCOORD4.z >= 1.0;
            }
            else
            {
                _836 = true;
            }
            if (_836)
            {
                _997 = 1.0;
                break;
            }
            float _845 = (in.in_var_TEXCOORD4.z - 0.00015000000712461769580841064453125) - (0.00038000001222826540470123291015625 * (1.0 - fast::clamp(abs(dot(_762, in.in_var_TEXCOORD5.xyz)), 0.0, 1.0)));
            bool _849;
            if (_802)
            {
                _849 = _208 >= 9.0;
            }
            else
            {
                _849 = false;
            }
            bool _854;
            if (!_849)
            {
                _854 = _208 >= 42.0;
            }
            else
            {
                _854 = true;
            }
            if (_854)
            {
                _997 = step(_845, dot(light_depth.sample(light_depthSmplr, _810, level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)));
                break;
            }
            float2 _863 = _810 / float2(in.in_var_TEXCOORD5.w);
            float2 _864 = _863 - float2(0.5);
            bool _869;
            if (!_802)
            {
                _869 = _208 >= 13.0;
            }
            else
            {
                _869 = true;
            }
            if (_869)
            {
                float4 _881 = step(float4(_845), ((light_depth.gather(light_depthSmplr, _810, int2(0), component::x) * 65280.0) + (light_depth.gather(light_depthSmplr, _810, int2(0), component::y) * 255.0)) * float4(1.525902189314365386962890625e-05));
                float2 _882 = fract(_864);
                float _885 = _882.x;
                _997 = mix(mix(_881.w, _881.z, _885), mix(_881.x, _881.y, _885), _882.y);
                break;
            }
            float2 _892 = floor(_863);
            float2 _893 = _864 - _892;
            float2 _894 = float2(0.5) - _893;
            float2 _896 = (_894 * 0.5) * _894;
            float2 _897 = float2(0.5) + _893;
            float2 _899 = (_897 * 0.5) * _897;
            float _900 = _896.x;
            float _902 = _899.x;
            float _903 = (1.0 - _900) - _902;
            float _904 = _896.y;
            float _906 = _899.y;
            float _907 = (1.0 - _904) - _906;
            float2 _909 = (_892 - float2(0.5)) * in.in_var_TEXCOORD5.w;
            float _986 = ((((((((_900 * _904) * step(_845, dot(light_depth.sample(light_depthSmplr, _909, level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + ((_903 * _904) * step(_845, dot(light_depth.sample(light_depthSmplr, (_909 + (float2(1.0, 0.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_902 * _904) * step(_845, dot(light_depth.sample(light_depthSmplr, (_909 + (float2(2.0, 0.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_900 * _907) * step(_845, dot(light_depth.sample(light_depthSmplr, (_909 + (float2(0.0, 1.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_903 * _907) * step(_845, dot(light_depth.sample(light_depthSmplr, (_909 + (float2(1.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_902 * _907) * step(_845, dot(light_depth.sample(light_depthSmplr, (_909 + (float2(2.0, 1.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_900 * _906) * step(_845, dot(light_depth.sample(light_depthSmplr, (_909 + (float2(0.0, 2.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + ((_903 * _906) * step(_845, dot(light_depth.sample(light_depthSmplr, (_909 + (float2(1.0, 2.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))));
            _997 = _986 + ((_902 * _906) * step(_845, dot(light_depth.sample(light_depthSmplr, (_909 + (float2(2.0) * in.in_var_TEXCOORD5.w)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))));
            break;
        } while(false);
        bool _1001;
        if (_780)
        {
            _1001 = _208 < 23.0;
        }
        else
        {
            _1001 = false;
        }
        float3 _1040;
        if (_1001)
        {
            float _1004 = dfdx(_396);
            float _1005 = dfdy(_396);
            float3 _1039;
            do
            {
                float3 _1015 = dfdx(in.in_var_TEXCOORD3);
                float3 _1016 = -_1015;
                float3 _1017 = dfdy(in.in_var_TEXCOORD3);
                float3 _1019 = cross(-_1017, _762);
                float _1021 = dot(_1016, _1019);
                if (abs(_1021) < 9.999999717180685365747194737196e-10)
                {
                    _1039 = _762;
                    break;
                }
                float3 _1031 = ((_1019 * _1004) + (cross(_762, _1016) * _1005)) * ((((in.in_var_TEXCOORD0.x < 0.3333333432674407958984375) ? 0.013999999500811100006103515625 : 0.00449999980628490447998046875) * (1.0 - smoothstep(7.0, 23.0, _208))) / (0.430000007152557373046875 * _1021));
                _1039 = fast::normalize(_762 - (_1031 * rsqrt(precise::max(1.0, dot(_1031, _1031) * 1.2345678806304931640625))));
                break;
            } while(false);
            _1040 = _1039;
        }
        else
        {
            _1040 = _762;
        }
        float _1041 = dot(_1040, in.in_var_TEXCOORD5.xyz);
        float _1045 = fast::clamp(0.5 + (0.5 * _1040.y), 0.0, 1.0);
        float _1048 = fast::clamp(in.in_var_TEXCOORD6.y, 0.0, 1.0);
        float3 _1049 = float3(_1045);
        float _1054 = precise::max(0.0, in.in_var_TEXCOORD8.x);
        float _1061;
        if (in.in_var_TEXCOORD8.x >= 0.0)
        {
            _1061 = 1.0 - smoothstep(0.119999997317790985107421875, 0.89999997615814208984375, _1054);
        }
        else
        {
            _1061 = 0.0;
        }
        float3 _1063 = mix(float3(0.2199999988079071044921875, 0.212999999523162841796875, 0.180000007152557373046875), float3(0.3400000035762786865234375, 0.449999988079071044921875, 0.569999992847442626953125), _1049) * _1048;
        float3 _1069 = float3(_1061);
        float _1077;
        if (_802)
        {
            _1077 = fast::clamp((_1041 + 0.25) * 0.800000011920928955078125, 0.0, 1.0);
        }
        else
        {
            _1077 = precise::max(_1041, 0.0);
        }
        float _1078 = _997 * _1077;
        float3 _1085 = mix(mix(float3(0.25, 0.23999999463558197021484375, 0.20000000298023223876953125), float3(0.3499999940395355224609375, 0.439999997615814208984375, 0.5), _1049) * _1048, mix(_1063 * float3(0.670000016689300537109375, 0.7400000095367431640625, 0.810000002384185791015625), _1063, float3(0.119999997317790985107421875 + (0.87999999523162841796875 * _997))), _1069) + (mix(float3(0.11200000345706939697265625, 0.09600000083446502685546875, 0.061999998986721038818359375), float3(0.19599999487400054931640625, 0.19599999487400054931640625, 0.14000000059604644775390625), _1049) * ((_1061 * (1.0 - smoothstep(0.02500000037252902984619140625, 0.449999988079071044921875, _1078))) * _1048));
        float3 _1088 = _1085 + (mix(float3(1.90999996662139892578125, 1.5499999523162841796875, 1.11000001430511474609375), float3(2.9200000762939453125, 2.2200000286102294921875, 1.480000019073486328125), _1069) * _1078);
        float _1091 = fast::clamp(-dot(_210, in.in_var_TEXCOORD5.xyz), 0.0, 1.0);
        float3 _1107;
        if (_802)
        {
            _1107 = _1088 + (mix(float3(0.790000021457672119140625, 0.689999997615814208984375, 0.23999999463558197021484375), float3(1.13999998569488525390625, 1.269999980926513671875, 0.540000021457672119140625), _1069) * ((_997 * (0.1500000059604644775390625 + (0.85000002384185791015625 * ((_1091 * _1091) * _1091)))) * (0.20000000298023223876953125 + (0.800000011920928955078125 * fast::clamp(0.2800000011920928955078125 - _1041, 0.0, 1.0)))));
        }
        else
        {
            _1107 = _1088;
        }
        float3 _1136 = ((_402 * (1.0 - (in.in_var_TEXCOORD8.z * (_802 ? 0.0999999940395355224609375 : 0.2299999892711639404296875)))) * sqrt(precise::max(mix(_1107, (_1085 * 1.41999995708465576171875) + (float3(0.1599999964237213134765625, 0.189999997615814208984375, 0.20999999344348907470703125) * (0.62000000476837158203125 + (0.37999999523162841796875 * _1045))), float3(0.800000011920928955078125 * _1054)), float3(0.0)))) + (float3(0.790000021457672119140625, 0.89999997615814208984375, 1.0) * ((((_802 ? 0.0349999964237213134765625 : 0.07099999487400054931640625) * in.in_var_TEXCOORD8.z) * (0.300000011920928955078125 + (0.699999988079071044921875 * _1045))) * powr(1.0 - fast::clamp(dot(_1040, _210), 0.0, 1.0), 3.0)));
        float _1141 = precise::max(_1136.x, precise::max(_1136.y, _1136.z));
        float _1143 = precise::max(0.0, _1141 - 0.829999983310699462890625);
        float3 _1151 = _1136 * (1.0 - ((_1061 * (_1143 / (0.17000000178813934326171875 + _1143))) * (_1143 / precise::max(0.001000000047497451305389404296875, _1141))));
        float3 _1206;
        do
        {
            if (in.in_var_TEXCOORD8.x < 0.0)
            {
                float _1157 = _1091 * _1091;
                _1206 = mix(_1151, mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_1157 * _1157)), float3(0.20999999344348907470703125 * smoothstep(19.0, 125.0, _208)));
                break;
            }
            float _1198 = _1091 * _1091;
            _1206 = mix(mix(mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_1198 * _1198)), float3(0.60000002384185791015625, 0.660000026226043701171875, 0.680000007152557373046875), float3(in.in_var_TEXCOORD8.x)), _1151, float3(exp2((-((((0.0008500000112690031528472900390625 + (((0.00038000001222826540470123291015625 * (1.0 - in.in_var_TEXCOORD8.x)) * _1091) * _1091)) + (0.00209999992512166500091552734375 * in.in_var_TEXCOORD8.x)) + (0.00650000013411045074462890625 * in.in_var_TEXCOORD8.y)) + ((0.0390000008046627044677734375 * in.in_var_TEXCOORD8.w) * dot(exp2((-precise::max(float3(0.0), float3(in.in_var_TEXCOORD9.x, (in.in_var_TEXCOORD9.x + in.in_var_TEXCOORD9.y) * 0.5, in.in_var_TEXCOORD9.y))) * 0.1599999964237213134765625), float3(0.20000000298023223876953125, 0.60000002384185791015625, 0.20000000298023223876953125))))) * precise::max(0.0, _208 - 2.2000000476837158203125))));
            break;
        } while(false);
        float3 _1328;
        do
        {
            float _1209 = precise::min(_208, 40.0);
            float _1225 = ((1.0 - smoothstep(0.3400000035762786865234375, 0.87000000476837158203125, in.in_var_TEXCOORD8.x)) * (1.0 - in.in_var_TEXCOORD8.y)) * (1.0 - smoothstep(1.0, 16.0, mix(in.in_var_TEXCOORD9.x, in.in_var_TEXCOORD9.y, (0.5 * _1209) / _208)));
            float _1228 = smoothstep(0.4799999892711639404296875, 0.839999973773956298828125, _1091) * smoothstep(3.0, 13.0, _208);
            bool _1234;
            if ((isunordered(in.in_var_TEXCOORD8.x, 0.0) || in.in_var_TEXCOORD8.x >= 0.0))
            {
                _1234 = (_1225 * _1228) < 0.02500000037252902984619140625;
            }
            else
            {
                _1234 = true;
            }
            if (_1234)
            {
                _1328 = _1206;
                break;
            }
            float _1237 = 1.25 - _1091;
            float3 _1243 = (in.in_var_TEXCOORD4 - in.in_var_TEXCOORD12) * (_1209 / _208);
            float3 _1245 = in.in_var_TEXCOORD12 + (_1243 * 0.16666667163372039794921875);
            float3 _1266 = in.in_var_TEXCOORD12 + (_1243 * 0.5);
            float3 _1288 = in.in_var_TEXCOORD12 + (_1243 * 0.833333313465118408203125);
            float _1319 = (precise::min(0.12999999523162841796875, _1209 * ((0.0013999999500811100006103515625 + (0.00319999991916120052337646484375 * in.in_var_TEXCOORD8.w)) + (0.000899999984540045261383056640625 * in.in_var_TEXCOORD8.z))) * ((((fast::clamp((1.0 - precise::max(abs(_1245.x), abs(_1245.y))) * 15.0, 0.0, 1.0) * step(_1245.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_1245.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + (fast::clamp((1.0 - precise::max(abs(_1266.x), abs(_1266.y))) * 15.0, 0.0, 1.0) * step(_1266.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_1266.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + (fast::clamp((1.0 - precise::max(abs(_1288.x), abs(_1288.y))) * 15.0, 0.0, 1.0) * step(_1288.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_1288.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) * 0.3333333432674407958984375)) * ((0.125 * rsqrt(_1237)) / _1237);
            _1328 = _1206 + ((float3(1.0, 0.839999973773956298828125, 0.61000001430511474609375) * ((_1319 * _1225) * _1228)) * (float3(1.0) - (fast::clamp(_1206, float3(0.0), float3(1.0)) * 0.550000011920928955078125)));
            break;
        } while(false);
        _1333 = float4(_1328, 1.0);
        break;
    } while(false);
    out.out_var_SV_Target0 = _1333;
    return out;
}

