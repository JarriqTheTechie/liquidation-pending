#pragma clang diagnostic ignored "-Wmissing-prototypes"
#pragma clang diagnostic ignored "-Wmissing-braces"

#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

template<typename T, size_t Num>
struct spvUnsafeArray
{
    T elements[Num ? Num : 1];
    
    thread T& operator [] (size_t pos) thread
    {
        return elements[pos];
    }
    constexpr const thread T& operator [] (size_t pos) const thread
    {
        return elements[pos];
    }
    
    device T& operator [] (size_t pos) device
    {
        return elements[pos];
    }
    constexpr const device T& operator [] (size_t pos) const device
    {
        return elements[pos];
    }
    
    constexpr const constant T& operator [] (size_t pos) const constant
    {
        return elements[pos];
    }
    
    threadgroup T& operator [] (size_t pos) threadgroup
    {
        return elements[pos];
    }
    constexpr const threadgroup T& operator [] (size_t pos) const threadgroup
    {
        return elements[pos];
    }
};

constant spvUnsafeArray<float2, 8> _252 = spvUnsafeArray<float2, 8>({ float2(1.0, 0.0), float2(0.800000011920928955078125, 0.60000002384185791015625), float2(0.0, 1.0), float2(-0.60000002384185791015625, 0.800000011920928955078125), float2(-1.0, 0.0), float2(-0.800000011920928955078125, -0.60000002384185791015625), float2(0.0, -1.0), float2(0.60000002384185791015625, -0.800000011920928955078125) });

struct trail_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct trail_fragment_in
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
    float2 in_var_TEXCOORD7 [[user(locn10)]];
};

fragment trail_fragment_out trail_fragment(trail_fragment_in in [[stage_in]], texture2d<float> albedo [[texture(0)]], texture2d<float> light_depth [[texture(1)]], texture2d<float> surface_detail [[texture(2)]], texture2d_array<float> floor_color [[texture(3)]], texture2d_array<float> floor_detail [[texture(4)]], sampler albedoSmplr [[sampler(0)]], sampler light_depthSmplr [[sampler(1)]], sampler surface_detailSmplr [[sampler(2)]], sampler floor_colorSmplr [[sampler(3)]], sampler floor_detailSmplr [[sampler(4)]])
{
    trail_fragment_out out = {};
    float3 _278 = fast::normalize(in.in_var_TEXCOORD2);
    float _280 = precise::max(length(in.in_var_TEXCOORD3), 0.001000000047497451305389404296875);
    float3 _282 = in.in_var_TEXCOORD3 / float3(_280);
    float _359;
    do
    {
        float2 _292 = (in.in_var_TEXCOORD4.xy * float2(0.5, -0.5)) + float2(0.5);
        float _293 = in.in_var_TEXCOORD5.w * 2.0;
        bool _304;
        if (!any(_292 < float2(_293)))
        {
            _304 = any(_292 > float2(1.0 - _293));
        }
        else
        {
            _304 = true;
        }
        bool _311;
        if (!_304)
        {
            _311 = in.in_var_TEXCOORD4.z <= 0.0;
        }
        else
        {
            _311 = true;
        }
        bool _318;
        if (!_311)
        {
            _318 = in.in_var_TEXCOORD4.z >= 1.0;
        }
        else
        {
            _318 = true;
        }
        if (_318)
        {
            _359 = 1.0;
            break;
        }
        float _327 = (in.in_var_TEXCOORD4.z - 0.00015000000712461769580841064453125) - (0.00038000001222826540470123291015625 * (1.0 - fast::clamp(abs(dot(_278, in.in_var_TEXCOORD5.xyz)), 0.0, 1.0)));
        if (_280 >= 42.0)
        {
            _359 = step(_327, dot(light_depth.sample(light_depthSmplr, _292, level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)));
            break;
        }
        float4 _348 = step(float4(_327), ((light_depth.gather(light_depthSmplr, _292, int2(0), component::x) * 65280.0) + (light_depth.gather(light_depthSmplr, _292, int2(0), component::y) * 255.0)) * float4(1.525902189314365386962890625e-05));
        float2 _349 = fract((_292 / float2(in.in_var_TEXCOORD5.w)) - float2(0.5));
        float _352 = _349.x;
        _359 = mix(mix(_348.w, _348.z, _352), mix(_348.x, _348.y, _352), _349.y);
        break;
    } while(false);
    float _361 = 1.0 - smoothstep(14.0, 38.0, _280);
    bool _368;
    if (in.in_var_TEXCOORD6.x != 6.0)
    {
        _368 = in.in_var_TEXCOORD6.x == 9.0;
    }
    else
    {
        _368 = true;
    }
    float3 _954;
    float4 _955;
    float3 _956;
    if (_368)
    {
        bool _485 = in.in_var_TEXCOORD6.x == 6.0;
        float _494;
        if (_485)
        {
            _494 = in.in_var_TEXCOORD1.x;
        }
        else
        {
            _494 = 1.0 - in.in_var_TEXCOORD0.x;
        }
        float _501;
        if (_485)
        {
            _501 = 1.0 - in.in_var_TEXCOORD0.x;
        }
        else
        {
            _501 = 0.0;
        }
        float _502 = _278.y;
        float _506 = precise::max(_501, fast::clamp((0.920000016689300537109375 - _502) * 2.2000000476837158203125, 0.0, 1.0));
        float _508 = 1.0 - smoothstep(9.0, 15.0, _280);
        float2 _517 = (_282.xz / float2(precise::max(0.430000007152557373046875, abs(dot(_278, _282))))) * (1.0 - smoothstep(3.0, 11.0, _280));
        float4 _813;
        float3 _814;
        if (_508 > 9.9999997473787516355514526367188e-05)
        {
            float2 _533 = float2((in.in_var_TEXCOORD7.x * 0.5) + (in.in_var_TEXCOORD7.y * 0.25), in.in_var_TEXCOORD7.y * 0.5);
            int2 _535 = int2(floor(_533));
            float2 _536 = fract(_533);
            float _537 = _536.x;
            float _538 = _536.y;
            int2 _541 = select(int2(0, 1), int2(1, 0), bool2(_537 > _538));
            float3 _549 = precise::max(float3(0.0), float3(1.0 - precise::max(_537, _538), abs(_537 - _538), precise::min(_537, _538)) - float3(0.054999999701976776123046875));
            float3 _269 = _549 * _549;
            float2 _551 = dfdx(in.in_var_TEXCOORD7);
            float2 _552 = dfdy(in.in_var_TEXCOORD7);
            float4 _557;
            float3 _559;
            float _561;
            _557 = float4(0.0);
            _559 = float3(0.0);
            _561 = 0.0;
            spvUnsafeArray<float2, 8> axes;
            bool _555;
            float4 _558;
            float3 _560;
            float _562;
            bool _554 = false;
            int _563 = 0;
            for (; _563 < 3; _554 = _555, _557 = _558, _559 = _560, _561 = _562, _563++)
            {
                uint _568 = uint(_563);
                if (_269[_568] > 0.0007999999797903001308441162109375)
                {
                    int2 _581;
                    if (_563 == 0)
                    {
                        _581 = int2(0);
                    }
                    else
                    {
                        _581 = select(int2(1), _541, bool2(_563 == 1));
                    }
                    float2 _583 = _536 - float2(_581);
                    float _585 = _583.y;
                    uint2 _592 = uint2(_535 + _581) & uint2(2047u);
                    uint _597 = (_592.x * 1597334677u) ^ (_592.y * 3812015801u);
                    uint _600 = (_597 ^ (_597 >> 16u)) * 2246822519u;
                    uint _602 = _600 ^ (_600 >> 13u);
                    float _606 = float((_602 >> 8u) & 255u) * 0.0039215688593685626983642578125;
                    if (!_554)
                    {
                        axes = _252;
                    }
                    uint _616 = _602 & 7u;
                    float2 _622 = float2(-axes[_616].y, axes[_616].x);
                    float2x2 _625 = float2x2(axes[_616], -_622) * ((0.839999973773956298828125 + (float((_602 >> 16u) & 255u) * 0.00117647065781056880950927734375)) * 0.689655125141143798828125);
                    float2 _631 = ((float2(_583.x - (0.5 * _585), _585) * 2.0) * _625) + float2(_606, float(_602 >> 24u) * 0.0039215688593685626983642578125);
                    float2 _632 = _551 * _625;
                    float2 _633 = _552 * _625;
                    float2 _634 = _517 * _625;
                    float _635 = _606 - 0.5;
                    float _639 = (in.in_var_TEXCOORD0.y + (_635 * 0.7799999713897705078125)) - (_506 * 0.119999997317790985107421875);
                    int _645 = ((float((_602 >> 22u) & 255u) * 0.0039215688593685626983642578125) < in.in_var_TEXCOORD1.y) ? 4 : 0;
                    bool _646 = _639 < 0.180000007152557373046875;
                    float _652;
                    if (_646)
                    {
                        _652 = smoothstep(-0.10999999940395355224609375, 0.180000007152557373046875, _639);
                    }
                    else
                    {
                        _652 = smoothstep(0.300000011920928955078125, 0.64999997615814208984375, _639);
                    }
                    float _657 = smoothstep(0.23000000417232513427734375, 0.7799999713897705078125, _494 + (_635 * 0.2729999721050262451171875));
                    bool _658 = _657 >= 0.999000012874603271484375;
                    int _660 = _658 ? 3 : (_646 ? _645 : 1);
                    float _661 = _658 ? 0.0 : _652;
                    bool _662 = _661 > 0.999000012874603271484375;
                    float _663 = _662 ? 0.0 : _661;
                    int _664 = _662 ? _660 : (_658 ? 3 : (_646 ? 2 : _645));
                    bool _665 = _508 > 0.0;
                    float4 _691;
                    float2 _692;
                    if (_665)
                    {
                        float3 _672 = float3(_631, float(_664));
                        float4 _673 = floor_detail.sample(floor_detailSmplr, _672.xy, uint(rint(_672.z)), gradient2d(_632, _633));
                        float _685;
                        if (_664 == 1)
                        {
                            _685 = 0.048000000417232513427734375;
                        }
                        else
                        {
                            float _684;
                            if (_664 == 2)
                            {
                                _684 = 0.0379999987781047821044921875;
                            }
                            else
                            {
                                _684 = (_664 == 0) ? 0.026000000536441802978515625 : 0.0240000002086162567138671875;
                            }
                            _685 = _684;
                        }
                        _691 = _673;
                        _692 = _631 + ((_634 * (_673.w - 0.4699999988079071044921875)) * _685);
                    }
                    else
                    {
                        _691 = float4(0.5, 0.5, 0.85000002384185791015625, 0.5);
                        _692 = _631;
                    }
                    float3 _697 = float3(_692, float(_664));
                    float3 _699 = floor_color.sample(floor_colorSmplr, _697.xy, uint(rint(_697.z)), gradient2d(_632, _633)).xyz;
                    float4 _750;
                    float3 _751;
                    if (_663 > 0.001000000047497451305389404296875)
                    {
                        float4 _728;
                        float2 _729;
                        if (_665)
                        {
                            float3 _709 = float3(_631, float(_660));
                            float4 _710 = floor_detail.sample(floor_detailSmplr, _709.xy, uint(rint(_709.z)), gradient2d(_632, _633));
                            float _722;
                            if (_660 == 1)
                            {
                                _722 = 0.048000000417232513427734375;
                            }
                            else
                            {
                                float _721;
                                if (_660 == 2)
                                {
                                    _721 = 0.0379999987781047821044921875;
                                }
                                else
                                {
                                    _721 = (_660 == 0) ? 0.026000000536441802978515625 : 0.0240000002086162567138671875;
                                }
                                _722 = _721;
                            }
                            _728 = _710;
                            _729 = _631 + ((_634 * (_710.w - 0.4699999988079071044921875)) * _722);
                        }
                        else
                        {
                            _728 = float4(0.5, 0.5, 0.85000002384185791015625, 0.5);
                            _729 = _631;
                        }
                        float3 _734 = float3(_729, float(_660));
                        float _745 = fast::clamp(_663 + ((((_728.w - _691.w) * _663) * (1.0 - _663)) * 1.14999997615814208984375), 0.0, 1.0);
                        _750 = mix(_691, _728, float4(_745));
                        _751 = mix(_699, floor_color.sample(floor_colorSmplr, _734.xy, uint(rint(_734.z)), gradient2d(_632, _633)).xyz, float3(_745));
                    }
                    else
                    {
                        _750 = _691;
                        _751 = _699;
                    }
                    bool _756;
                    if (_657 > 0.001000000047497451305389404296875)
                    {
                        _756 = _657 < 0.999000012874603271484375;
                    }
                    else
                    {
                        _756 = false;
                    }
                    float4 _783;
                    float3 _784;
                    if (_756)
                    {
                        float4 _771;
                        float2 _772;
                        if (_665)
                        {
                            float3 _764 = float3(_631, 3.0);
                            float4 _765 = floor_detail.sample(floor_detailSmplr, _764.xy, uint(rint(_764.z)), gradient2d(_632, _633));
                            _771 = _765;
                            _772 = _631 + ((_634 * (_765.w - 0.4699999988079071044921875)) * 0.0240000002086162567138671875);
                        }
                        else
                        {
                            _771 = float4(0.5, 0.5, 0.85000002384185791015625, 0.5);
                            _772 = _631;
                        }
                        float3 _776 = float3(_772, 3.0);
                        _783 = mix(_750, _771, float4(_657));
                        _784 = mix(_751, floor_color.sample(floor_colorSmplr, _776.xy, uint(rint(_776.z)), gradient2d(_632, _633)).xyz, float3(_657));
                    }
                    else
                    {
                        _783 = _750;
                        _784 = _751;
                    }
                    float2 _788 = ((_783.xy * 255.0) - float2(128.0)) * float2(0.0078740157186985015869140625);
                    float2 _793 = (axes[_616] * _788.x) + (_622 * _788.y);
                    float _803 = _269[_568] * (0.579999983310699462890625 + _783.w);
                    _555 = _554 ? _554 : true;
                    _558 = _557 + (float4(_793.x, _793.y, _783.z, _783.w) * _803);
                    _560 = _559 + ((_784 * (0.910000026226043701171875 + (float((_602 >> 3u) & 31u) * 0.005161290057003498077392578125))) * _803);
                    _562 = _561 + _803;
                }
                else
                {
                    _555 = _554;
                    _558 = _557;
                    _560 = _559;
                    _562 = _561;
                }
            }
            _813 = _557 / float4(_561);
            _814 = _559 / float3(_561);
        }
        else
        {
            _813 = float4(0.0, 0.0, 0.839999973773956298828125, 0.5);
            _814 = float3(0.0);
        }
        float3 _934;
        if (_508 < 0.99989998340606689453125)
        {
            float3 _826 = float3(dot(in.in_var_TEXCOORD7, float2(11.0, 3.0)), dot(in.in_var_TEXCOORD7, float2(-5.0, 17.0)), dot(in.in_var_TEXCOORD7, float2(2.0, -7.0))) * 0.02454369328916072845458984375;
            float3 _831 = sin(_826 + (sin(_826.zxy) * 1.89999997615814208984375));
            float2 _837 = float2(dot(in.in_var_TEXCOORD7, float2(0.625, 0.375)), dot(in.in_var_TEXCOORD7, float2(0.375, -0.625))) + (_831.xy * 0.579999983310699462890625);
            float2 _838 = dfdx(_837);
            float2 _839 = dfdy(_837);
            float _840 = _831.z;
            float _847 = ((in.in_var_TEXCOORD0.y + (0.23999999463558197021484375 * _840)) + (0.180000007152557373046875 * _831.x)) - (_506 * 0.119999997317790985107421875);
            float _848 = _831.y;
            float _851 = smoothstep(0.20000000298023223876953125, 0.800000011920928955078125, _494 + (0.100000001490116119384765625 * _848));
            float3 _916;
            if (_851 < 0.999000012874603271484375)
            {
                float _855 = smoothstep(-0.10999999940395355224609375, 0.17000000178813934326171875, _847);
                float _856 = 1.0 - _855;
                float _857 = smoothstep(0.2800000011920928955078125, 0.64999997615814208984375, _847);
                bool _862;
                if (_856 < 0.999000012874603271484375)
                {
                    _862 = _857 < 0.999000012874603271484375;
                }
                else
                {
                    _862 = false;
                }
                float3 _886;
                if (_862)
                {
                    float _866 = _837.x;
                    float3 _868 = float3(_866, _837.y, 0.0);
                    float3 _870 = floor_color.sample(floor_colorSmplr, _868.xy, uint(rint(_868.z)), gradient2d(_838, _839)).xyz;
                    float _873 = smoothstep(0.2199999988079071044921875, 0.7200000286102294921875, in.in_var_TEXCOORD1.y + (0.300000011920928955078125 * _848));
                    float3 _883;
                    if (_873 > 0.00200000009499490261077880859375)
                    {
                        float3 _878 = float3(_866, _837.y, 4.0);
                        _883 = mix(_870, floor_color.sample(floor_colorSmplr, _878.xy, uint(rint(_878.z)), gradient2d(_838, _839)).xyz, float3(_873));
                    }
                    else
                    {
                        _883 = _870;
                    }
                    _886 = _883 * (_855 - _857);
                }
                else
                {
                    _886 = float3(0.0);
                }
                float3 _902;
                if (_857 > 0.001000000047497451305389404296875)
                {
                    float3 _895 = float3(_837.yx + float2(0.20999999344348907470703125), 1.0);
                    _902 = _886 + (floor_color.sample(floor_colorSmplr, _895.xy, uint(rint(_895.z)), gradient2d(_838.yx, _839.yx)).xyz * _857);
                }
                else
                {
                    _902 = _886;
                }
                float3 _915;
                if (_856 > 0.001000000047497451305389404296875)
                {
                    float3 _910 = float3(_837 + float2(0.709999978542327880859375), 2.0);
                    _915 = _902 + (floor_color.sample(floor_colorSmplr, _910.xy, uint(rint(_910.z)), gradient2d(_838, _839)).xyz * _856);
                }
                else
                {
                    _915 = _902;
                }
                _916 = _915;
            }
            else
            {
                _916 = float3(0.0);
            }
            float3 _928;
            if (_851 > 0.001000000047497451305389404296875)
            {
                float3 _923 = float3(_837, 3.0);
                _928 = mix(_916, floor_color.sample(floor_colorSmplr, _923.xy, uint(rint(_923.z)), gradient2d(_838, _839)).xyz, float3(_851));
            }
            else
            {
                _928 = _916;
            }
            _934 = mix(_928 * (0.980000019073486328125 + (0.054999999701976776123046875 * _840)), _814, float3(_508));
        }
        else
        {
            _934 = _814;
        }
        float3 _938 = fast::normalize(float3(_502, -_278.x, 0.0));
        float2 _940 = _813.xy * _508;
        _954 = fast::normalize(((_938 * _940.x) + (cross(_938, _278) * _940.y)) + (_278 * sqrt(fast::clamp(1.0 - dot(_940, _940), 0.0, 1.0))));
        _955 = _813;
        _956 = _934;
    }
    else
    {
        bool _372 = in.in_var_TEXCOORD6.x == 10.0;
        float3 _377;
        if (_372)
        {
            _377 = in.in_var_TEXCOORD1.xyy;
        }
        else
        {
            _377 = in.in_var_TEXCOORD1;
        }
        float4 _379 = albedo.sample(albedoSmplr, in.in_var_TEXCOORD0);
        float3 _381 = _377 * _379.xyz;
        float4 _383 = surface_detail.sample(surface_detailSmplr, in.in_var_TEXCOORD0);
        bool _389;
        if (_372)
        {
            _389 = in.in_var_TEXCOORD1.z > 0.0199999995529651641845703125;
        }
        else
        {
            _389 = false;
        }
        float4 _419;
        float3 _420;
        if (_389)
        {
            float3 _395 = float3(in.in_var_TEXCOORD0, 5.0);
            float4 _396 = floor_color.sample(floor_colorSmplr, _395.xy, uint(rint(_395.z)));
            float4 _399 = floor_detail.sample(floor_detailSmplr, _395.xy, uint(rint(_395.z)));
            float _412 = smoothstep(0.10999999940395355224609375, 0.85000002384185791015625, (in.in_var_TEXCOORD1.z + (0.319999992847442626953125 * (_399.w - _383.w))) + (0.64999997615814208984375 * (_396.y - _396.x)));
            _419 = mix(_383, _399, float4(_412));
            _420 = mix(_381, in.in_var_TEXCOORD1.xyy * _396.xyz, float3(_412));
        }
        else
        {
            _419 = _383;
            _420 = _381;
        }
        float2 _425 = ((_419.xy * 255.0) - float2(128.0)) * (_361 * 0.0078740157186985015869140625);
        float3 _484;
        do
        {
            float3 _428 = dfdx(in.in_var_TEXCOORD3);
            float3 _429 = -_428;
            float3 _430 = dfdy(in.in_var_TEXCOORD3);
            float3 _431 = -_430;
            float2 _432 = dfdx(in.in_var_TEXCOORD0);
            float2 _433 = dfdy(in.in_var_TEXCOORD0);
            float _434 = _432.x;
            float _435 = _433.y;
            float _437 = _432.y;
            float _438 = _433.x;
            float _440 = (_434 * _435) - (_437 * _438);
            float _446 = float(int(sign(_440)));
            float3 _447 = ((_429 * _435) - (_431 * _437)) * _446;
            float3 _450 = _447 - (_278 * dot(_447, _278));
            float _451 = abs(_440);
            bool _457;
            if ((isunordered(_451, 9.9999999600419720025001879548654e-13) || _451 >= 9.9999999600419720025001879548654e-13))
            {
                _457 = dot(_450, _450) < 9.9999996826552253889678874634872e-21;
            }
            else
            {
                _457 = true;
            }
            if (_457)
            {
                _484 = _278;
                break;
            }
            float3 _460 = fast::normalize(_450);
            float3 _465 = cross(_278, _460);
            _484 = fast::normalize(((_460 * _425.x) + ((_465 * float(-int(sign(dot(_465, ((_431 * _434) - (_429 * _438)) * _446))))) * _425.y)) + (_278 * sqrt(fast::clamp(1.0 - dot(_425, _425), 0.0, 1.0))));
            break;
        } while(false);
        _954 = _484;
        _955 = _419;
        _956 = _420;
    }
    float _960 = fast::clamp(_955.z, 0.2199999988079071044921875, 1.0);
    float _971 = dot(_954, in.in_var_TEXCOORD5.xyz);
    float _978 = fast::clamp(0.5 + (0.5 * _954.y), 0.0, 1.0);
    float _981 = fast::clamp(in.in_var_TEXCOORD6.y, 0.0, 1.0);
    float3 _982 = float3(_978);
    float _987 = precise::max(0.0, in.in_var_TEXCOORD8.x);
    float _994;
    if (in.in_var_TEXCOORD8.x >= 0.0)
    {
        _994 = 1.0 - smoothstep(0.119999997317790985107421875, 0.89999997615814208984375, _987);
    }
    else
    {
        _994 = 0.0;
    }
    float3 _996 = mix(float3(0.2199999988079071044921875, 0.212999999523162841796875, 0.180000007152557373046875), float3(0.3400000035762786865234375, 0.449999988079071044921875, 0.569999992847442626953125), _982) * _981;
    float3 _1002 = float3(_994);
    float _1005 = _359 * precise::max(_971, 0.0);
    float3 _1012 = mix(mix(float3(0.25, 0.23999999463558197021484375, 0.20000000298023223876953125), float3(0.3499999940395355224609375, 0.439999997615814208984375, 0.5), _982) * _981, mix(_996 * float3(0.670000016689300537109375, 0.7400000095367431640625, 0.810000002384185791015625), _996, float3(0.119999997317790985107421875 + (0.87999999523162841796875 * _359))), _1002) + (mix(float3(0.11200000345706939697265625, 0.09600000083446502685546875, 0.061999998986721038818359375), float3(0.19599999487400054931640625, 0.19599999487400054931640625, 0.14000000059604644775390625), _982) * ((_994 * (1.0 - smoothstep(0.02500000037252902984619140625, 0.449999988079071044921875, _1005))) * _981));
    float _1018 = fast::clamp(-dot(_282, in.in_var_TEXCOORD5.xyz), 0.0, 1.0);
    float3 _1050 = ((_956 * (1.0 - (in.in_var_TEXCOORD8.z * 0.2299999892711639404296875))) * sqrt(precise::max(mix(_1012 + (mix(float3(1.90999996662139892578125, 1.5499999523162841796875, 1.11000001430511474609375), float3(2.9200000762939453125, 2.2200000286102294921875, 1.480000019073486328125), _1002) * _1005), (_1012 * 1.41999995708465576171875) + (float3(0.1599999964237213134765625, 0.189999997615814208984375, 0.20999999344348907470703125) * (0.62000000476837158203125 + (0.37999999523162841796875 * _978))), float3(0.800000011920928955078125 * _987)), float3(0.0)))) + (float3((((0.01600000075995922088623046875 * (1.0 - (0.7400000095367431640625 * _960))) * powr(fast::clamp(dot(_954, fast::normalize(_282 + in.in_var_TEXCOORD5.xyz)), 0.0, 1.0), mix(90.0, 5.0, _960 * _960))) * ((_361 * _359) * fast::clamp(_971, 0.0, 1.0))) * (1.0 - (_987 * 0.64999997615814208984375))) + (float3(0.790000021457672119140625, 0.89999997615814208984375, 1.0) * (((0.07099999487400054931640625 * in.in_var_TEXCOORD8.z) * (0.300000011920928955078125 + (0.699999988079071044921875 * _978))) * powr(1.0 - fast::clamp(dot(_954, _282), 0.0, 1.0), 3.0))));
    float _1055 = precise::max(_1050.x, precise::max(_1050.y, _1050.z));
    float _1057 = precise::max(0.0, _1055 - 0.829999983310699462890625);
    float3 _1065 = _1050 * (1.0 - ((_994 * (_1057 / (0.17000000178813934326171875 + _1057))) * (_1057 / precise::max(0.001000000047497451305389404296875, _1055))));
    float3 _1120;
    do
    {
        if (in.in_var_TEXCOORD8.x < 0.0)
        {
            float _1071 = _1018 * _1018;
            _1120 = mix(_1065, mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_1071 * _1071)), float3(0.20999999344348907470703125 * smoothstep(19.0, 125.0, _280)));
            break;
        }
        float _1112 = _1018 * _1018;
        _1120 = mix(mix(mix(float3(0.4699999988079071044921875, 0.579999983310699462890625, 0.660000026226043701171875), float3(0.819999992847442626953125, 0.7400000095367431640625, 0.60000002384185791015625), float3(_1112 * _1112)), float3(0.60000002384185791015625, 0.660000026226043701171875, 0.680000007152557373046875), float3(in.in_var_TEXCOORD8.x)), _1065, float3(exp2((-((((0.0008500000112690031528472900390625 + (((0.00038000001222826540470123291015625 * (1.0 - in.in_var_TEXCOORD8.x)) * _1018) * _1018)) + (0.00209999992512166500091552734375 * in.in_var_TEXCOORD8.x)) + (0.00650000013411045074462890625 * in.in_var_TEXCOORD8.y)) + ((0.0390000008046627044677734375 * in.in_var_TEXCOORD8.w) * dot(exp2((-precise::max(float3(0.0), float3(in.in_var_TEXCOORD9.x, (in.in_var_TEXCOORD9.x + in.in_var_TEXCOORD9.y) * 0.5, in.in_var_TEXCOORD9.y))) * 0.1599999964237213134765625), float3(0.20000000298023223876953125, 0.60000002384185791015625, 0.20000000298023223876953125))))) * precise::max(0.0, _280 - 2.2000000476837158203125))));
        break;
    } while(false);
    float3 _1242;
    do
    {
        float _1123 = precise::min(_280, 40.0);
        float _1139 = ((1.0 - smoothstep(0.3400000035762786865234375, 0.87000000476837158203125, in.in_var_TEXCOORD8.x)) * (1.0 - in.in_var_TEXCOORD8.y)) * (1.0 - smoothstep(1.0, 16.0, mix(in.in_var_TEXCOORD9.x, in.in_var_TEXCOORD9.y, (0.5 * _1123) / _280)));
        float _1142 = smoothstep(0.4799999892711639404296875, 0.839999973773956298828125, _1018) * smoothstep(3.0, 13.0, _280);
        bool _1148;
        if ((isunordered(in.in_var_TEXCOORD8.x, 0.0) || in.in_var_TEXCOORD8.x >= 0.0))
        {
            _1148 = (_1139 * _1142) < 0.02500000037252902984619140625;
        }
        else
        {
            _1148 = true;
        }
        if (_1148)
        {
            _1242 = _1120;
            break;
        }
        float _1151 = 1.25 - _1018;
        float3 _1157 = (in.in_var_TEXCOORD4 - in.in_var_TEXCOORD12) * (_1123 / _280);
        float3 _1159 = in.in_var_TEXCOORD12 + (_1157 * 0.16666667163372039794921875);
        float3 _1180 = in.in_var_TEXCOORD12 + (_1157 * 0.5);
        float3 _1202 = in.in_var_TEXCOORD12 + (_1157 * 0.833333313465118408203125);
        float _1233 = (precise::min(0.12999999523162841796875, _1123 * ((0.0013999999500811100006103515625 + (0.00319999991916120052337646484375 * in.in_var_TEXCOORD8.w)) + (0.000899999984540045261383056640625 * in.in_var_TEXCOORD8.z))) * ((((fast::clamp((1.0 - precise::max(abs(_1159.x), abs(_1159.y))) * 15.0, 0.0, 1.0) * step(_1159.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_1159.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)))) + (fast::clamp((1.0 - precise::max(abs(_1180.x), abs(_1180.y))) * 15.0, 0.0, 1.0) * step(_1180.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_1180.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) + (fast::clamp((1.0 - precise::max(abs(_1202.x), abs(_1202.y))) * 15.0, 0.0, 1.0) * step(_1202.z - 0.00018000000272877514362335205078125, dot(light_depth.sample(light_depthSmplr, ((_1202.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375))))) * 0.3333333432674407958984375)) * ((0.125 * rsqrt(_1151)) / _1151);
        _1242 = _1120 + ((float3(1.0, 0.839999973773956298828125, 0.61000001430511474609375) * ((_1233 * _1139) * _1142)) * (float3(1.0) - (fast::clamp(_1120, float3(0.0), float3(1.0)) * 0.550000011920928955078125)));
        break;
    } while(false);
    out.out_var_SV_Target0 = float4(_1242, 1.0);
    return out;
}

