// Screen-space contrast filter. Preserve flat regions and horizontal/vertical edges.
float4 north = sample_at(uv - float2(0, texel_size.y));
float4 south = sample_at(uv + float2(0, texel_size.y));
float4 west = sample_at(uv - float2(texel_size.x, 0));
float4 east = sample_at(uv + float2(texel_size.x, 0));
float3 weights = float3(0.2126, 0.7152, 0.0722);
float gx = abs(dot(east.rgb - west.rgb, weights));
float gy = abs(dot(south.rgb - north.rgb, weights));
float blend = smoothstep(0.05, 0.3, min(gx, gy));
return lerp(color, (north + south + west + east + color * 4) * 0.125, blend);
