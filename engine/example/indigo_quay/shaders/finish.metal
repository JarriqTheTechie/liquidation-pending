#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_Resolve
{
    float4 pixel;
    float4 lens;
};

struct finish_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct finish_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
};

fragment finish_out finish(finish_in in [[stage_in]], constant type_Resolve& Resolve [[buffer(0)]], texture2d<float> frame [[texture(0)]], texture2d<float> depths [[texture(1)]], texture2d<float> paper [[texture(2)]], sampler frameSmplr [[sampler(0)]], sampler depthsSmplr [[sampler(1)]], sampler paperSmplr [[sampler(2)]])
{
    finish_out out = {};
    float4 _127 = frame.sample(frameSmplr, in.in_var_TEXCOORD0, level(0.0));
    float3 _128 = _127.xyz;
    float _133 = dot(frame.sample(frameSmplr, (in.in_var_TEXCOORD0 - Resolve.pixel.xy), level(0.0)).xyz, float3(0.2989999949932098388671875, 0.58700001239776611328125, 0.114000000059604644775390625));
    float _142 = dot(frame.sample(frameSmplr, (in.in_var_TEXCOORD0 + float2(Resolve.pixel.x, -Resolve.pixel.y)), level(0.0)).xyz, float3(0.2989999949932098388671875, 0.58700001239776611328125, 0.114000000059604644775390625));
    float _149 = dot(frame.sample(frameSmplr, (in.in_var_TEXCOORD0 + float2(-Resolve.pixel.x, Resolve.pixel.y)), level(0.0)).xyz, float3(0.2989999949932098388671875, 0.58700001239776611328125, 0.114000000059604644775390625));
    float _154 = dot(frame.sample(frameSmplr, (in.in_var_TEXCOORD0 + Resolve.pixel.xy), level(0.0)).xyz, float3(0.2989999949932098388671875, 0.58700001239776611328125, 0.114000000059604644775390625));
    float _155 = dot(_128, float3(0.2989999949932098388671875, 0.58700001239776611328125, 0.114000000059604644775390625));
    float _159 = precise::min(_155, precise::min(precise::min(_133, _142), precise::min(_149, _154)));
    float _163 = precise::max(_155, precise::max(precise::max(_133, _142), precise::max(_149, _154)));
    float3 _226;
    if ((_163 - _159) > precise::max(0.0350000001490116119384765625, _163 * 0.104999996721744537353515625))
    {
        float _170 = _133 + _142;
        float _173 = -((_170 - _149) - _154);
        float _176 = ((_133 + _149) - _142) - _154;
        float2 _189 = fast::clamp(float2(_173, _176) / float2(precise::min(abs(_173), abs(_176)) + precise::max(((_170 + _149) + _154) * 0.026000000536441802978515625, 0.0130000002682209014892578125)), float2(-5.0), float2(5.0)) * Resolve.pixel.xy;
        float2 _191 = _189 * float2(0.16666667163372039794921875);
        float3 _200 = (frame.sample(frameSmplr, (in.in_var_TEXCOORD0 - _191), level(0.0)).xyz + frame.sample(frameSmplr, (in.in_var_TEXCOORD0 + _191), level(0.0)).xyz) * 0.5;
        float2 _203 = _189 * 0.5;
        float3 _213 = (_200 * 0.5) + ((frame.sample(frameSmplr, (in.in_var_TEXCOORD0 - _203), level(0.0)).xyz + frame.sample(frameSmplr, (in.in_var_TEXCOORD0 + _203), level(0.0)).xyz) * 0.25);
        float _214 = dot(_213, float3(0.2989999949932098388671875, 0.58700001239776611328125, 0.114000000059604644775390625));
        bool _219;
        if ((isunordered(_214, _159) || _214 >= _159))
        {
            _219 = _214 > _163;
        }
        else
        {
            _219 = true;
        }
        _226 = mix(_128, select(_213, _200, bool3(_219)), float3(mix(0.449999988079071044921875, 0.86000001430511474609375, _127.w)));
    }
    else
    {
        _226 = _128;
    }
    float _234 = Resolve.lens.x * Resolve.lens.y;
    float _235 = Resolve.lens.y - Resolve.lens.x;
    float3 _254 = float3(((2.0 * in.in_var_TEXCOORD0.x) - 1.0) * Resolve.lens.z, (1.0 - (2.0 * in.in_var_TEXCOORD0.y)) * Resolve.lens.w, 1.0) * (_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, in.in_var_TEXCOORD0, level(0.0)).x * _235)));
    float3 _255 = dfdx(_254);
    float3 _256 = dfdy(_254);
    float3 _257 = cross(_255, _256);
    float3 _261 = _257 * rsqrt(precise::max(dot(_257, _257), 1.0000000036274937255387218471014e-15));
    float3 _267;
    if (dot(_261, _254) > 0.0)
    {
        _267 = -_261;
    }
    else
    {
        _267 = _261;
    }
    float _268 = _254.z;
    float3 _480;
    if (_268 < 38.0)
    {
        float2 _276 = Resolve.lens.zw * (2.0 * _268);
        float2 _278 = in.in_var_TEXCOORD0 + (float2(0.14400000870227813720703125, 0.1080000102519989013671875) / _276);
        float3 _295 = (float3(((2.0 * _278.x) - 1.0) * Resolve.lens.z, (1.0 - (2.0 * _278.y)) * Resolve.lens.w, 1.0) * (_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _278, level(0.0)).x * _235)))) - _254;
        float _296 = dot(_295, _295);
        float2 _308 = in.in_var_TEXCOORD0 + (float2(-0.14400000870227813720703125, -0.1080000102519989013671875) / _276);
        float3 _325 = (float3(((2.0 * _308.x) - 1.0) * Resolve.lens.z, (1.0 - (2.0 * _308.y)) * Resolve.lens.w, 1.0) * (_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _308, level(0.0)).x * _235)))) - _254;
        float _326 = dot(_325, _325);
        float2 _339 = in.in_var_TEXCOORD0 + (float2(-0.1920000016689300537109375, 0.2560000121593475341796875) / _276);
        float3 _356 = (float3(((2.0 * _339.x) - 1.0) * Resolve.lens.z, (1.0 - (2.0 * _339.y)) * Resolve.lens.w, 1.0) * (_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _339, level(0.0)).x * _235)))) - _254;
        float _357 = dot(_356, _356);
        float2 _370 = in.in_var_TEXCOORD0 + (float2(0.1920000016689300537109375, -0.2560000121593475341796875) / _276);
        float3 _387 = (float3(((2.0 * _370.x) - 1.0) * Resolve.lens.z, (1.0 - (2.0 * _370.y)) * Resolve.lens.w, 1.0) * (_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _370, level(0.0)).x * _235)))) - _254;
        float _388 = dot(_387, _387);
        float _399 = (((precise::max(0.0, (dot(_295, _267) * rsqrt(precise::max(9.9999997473787516355514526367188e-06, _296))) - 0.100000001490116119384765625) * fast::clamp(1.0 - (_296 * 7.7160491943359375), 0.0, 1.0)) + (precise::max(0.0, (dot(_325, _267) * rsqrt(precise::max(9.9999997473787516355514526367188e-06, _326))) - 0.100000001490116119384765625) * fast::clamp(1.0 - (_326 * 7.7160491943359375), 0.0, 1.0))) + (precise::max(0.0, (dot(_356, _267) * rsqrt(precise::max(9.9999997473787516355514526367188e-06, _357))) - 0.100000001490116119384765625) * fast::clamp(1.0 - (_357 * 2.44140625), 0.0, 1.0))) + (precise::max(0.0, (dot(_387, _267) * rsqrt(precise::max(9.9999997473787516355514526367188e-06, _388))) - 0.100000001490116119384765625) * fast::clamp(1.0 - (_388 * 2.44140625), 0.0, 1.0));
        float _470;
        if (_268 < 14.0)
        {
            float2 _408 = in.in_var_TEXCOORD0 + (float2(0.063000001013278961181640625, 0.0) / _276);
            float3 _425 = (float3(((2.0 * _408.x) - 1.0) * Resolve.lens.z, (1.0 - (2.0 * _408.y)) * Resolve.lens.w, 1.0) * (_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _408, level(0.0)).x * _235)))) - _254;
            float _426 = dot(_425, _425);
            float2 _438 = in.in_var_TEXCOORD0 + (float2(-0.063000001013278961181640625, 0.0) / _276);
            float3 _455 = (float3(((2.0 * _438.x) - 1.0) * Resolve.lens.z, (1.0 - (2.0 * _438.y)) * Resolve.lens.w, 1.0) * (_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _438, level(0.0)).x * _235)))) - _254;
            float _456 = dot(_455, _455);
            _470 = _399 + ((0.839999973773956298828125 * fast::clamp((14.0 - _268) * 0.23000000417232513427734375, 0.0, 1.0)) * ((precise::max(0.0, (dot(_425, _267) * rsqrt(precise::max(9.9999997473787516355514526367188e-06, _426))) - 0.100000001490116119384765625) * fast::clamp(1.0 - (_426 * 62.988155364990234375), 0.0, 1.0)) + (precise::max(0.0, (dot(_455, _267) * rsqrt(precise::max(9.9999997473787516355514526367188e-06, _456))) - 0.100000001490116119384765625) * fast::clamp(1.0 - (_456 * 62.988155364990234375), 0.0, 1.0))));
        }
        else
        {
            _470 = _399;
        }
        _480 = _226 * (float3(1.0) - ((float3(1.0, 0.89999997615814208984375, 0.680000007152557373046875) * precise::min(0.2599999904632568359375, _470 * 0.1500000059604644775390625)) * fast::clamp((38.0 - _268) * 0.1500000059604644775390625, 0.0, 1.0)));
    }
    else
    {
        _480 = _226;
    }
    float3 _484 = fast::clamp(((_480 - float3(0.449999988079071044921875)) * 1.03499996662139892578125) + float3(0.449999988079071044921875), float3(0.0), float3(1.0));
    float3 _639;
    if (Resolve.pixel.z > 0.5)
    {
        float2 _493 = Resolve.pixel.xy * Resolve.pixel.w;
        float3 _499 = paper.sample(paperSmplr, (in.in_var_TEXCOORD0 / (_493 * 428.0)), level(0.0)).xyz - float3(0.5);
        float2 _500 = _493 * 1.7999999523162841796875;
        float2 _503 = float2(_500.x, 0.0);
        float2 _504 = in.in_var_TEXCOORD0 - _503;
        float3 _506 = frame.sample(frameSmplr, _504, level(0.0)).xyz;
        float2 _508 = in.in_var_TEXCOORD0 + _503;
        float3 _510 = frame.sample(frameSmplr, _508, level(0.0)).xyz;
        float2 _513 = float2(0.0, _500.y);
        float2 _514 = in.in_var_TEXCOORD0 - _513;
        float3 _516 = frame.sample(frameSmplr, _514, level(0.0)).xyz;
        float2 _518 = in.in_var_TEXCOORD0 + _513;
        float3 _520 = frame.sample(frameSmplr, _518, level(0.0)).xyz;
        float3 _521 = _506 - _128;
        float _531 = precise::max(0.02500000037252902984619140625, _268 * 0.01200000010430812835693359375);
        float _532 = _531 * 2.0;
        float _540 = (1.0 - smoothstep(_531, _532, abs((_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _504, level(0.0)).x * _235))) - _268))) * (1.0 / (1.0 + (dot(_521 * _521, float3(0.300000011920928955078125, 0.5299999713897705078125, 0.17000000178813934326171875)) * 400.0)));
        float3 _541 = _510 - _128;
        float _557 = (1.0 - smoothstep(_531, _532, abs((_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _508, level(0.0)).x * _235))) - _268))) * (1.0 / (1.0 + (dot(_541 * _541, float3(0.300000011920928955078125, 0.5299999713897705078125, 0.17000000178813934326171875)) * 400.0)));
        float3 _558 = _516 - _128;
        float _574 = (1.0 - smoothstep(_531, _532, abs((_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _514, level(0.0)).x * _235))) - _268))) * (1.0 / (1.0 + (dot(_558 * _558, float3(0.300000011920928955078125, 0.5299999713897705078125, 0.17000000178813934326171875)) * 400.0)));
        float3 _575 = _520 - _128;
        float _591 = (1.0 - smoothstep(_531, _532, abs((_234 / (Resolve.lens.y - (depths.sample(depthsSmplr, _518, level(0.0)).x * _235))) - _268))) * (1.0 / (1.0 + (dot(_575 * _575, float3(0.300000011920928955078125, 0.5299999713897705078125, 0.17000000178813934326171875)) * 400.0)));
        float3 _609 = fast::clamp(_484 + (((((((((_506 * _540) + (_510 * _557)) + (_516 * _574)) + (_520 * _591)) + _128) / float3(1.0 + dot(float4(_540, _557, _574, _591), float4(1.0)))) - _128) * 0.519999980926513671875) * _127.w), float3(0.0), float3(1.0));
        float _610 = dot(_609, float3(0.2989999949932098388671875, 0.58700001239776611328125, 0.114000000059604644775390625));
        _639 = fast::clamp(mix(mix(_609, _609 * float3(0.95899999141693115234375, 0.97899997234344482421875, 1.00499999523162841796875), float3(0.699999988079071044921875 * (1.0 - smoothstep(0.12999999523162841796875, 0.670000016689300537109375, _610)))), float3(1.0, 0.9769999980926513671875, 0.92900002002716064453125), float3(0.017999999225139617919921875 + (0.05200000107288360595703125 * smoothstep(0.4900000095367431640625, 0.939999997615814208984375, _610)))) + float3((((_499.x * 0.02899999916553497314453125) + (_499.y * 0.00999999977648258209228515625)) + (_499.z * 0.0089999996125698089599609375)) * (0.4199999868869781494140625 + (0.579999983310699462890625 * sin(fast::clamp(_610, 0.0, 1.0) * 3.141590118408203125)))), float3(0.0), float3(1.0));
    }
    else
    {
        _639 = _484;
    }
    out.out_var_SV_Target0 = float4(_639, 1.0);
    return out;
}

