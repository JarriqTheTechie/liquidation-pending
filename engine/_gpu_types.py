"""ctypes layouts for the SDL3 GPU structures used to upload and draw meshes."""

import ctypes as c

from . import _handles as h


class TransferBufferLocation(c.Structure):
    _fields_ = [
        ("transfer_buffer", h.TransferBuffer),
        ("offset", c.c_uint32),
    ]


class BufferRegion(c.Structure):
    _fields_ = [
        ("buffer", h.Buffer),
        ("offset", c.c_uint32),
        ("size", c.c_uint32),
    ]


class TextureTransferInfo(c.Structure):
    _fields_ = [("transfer_buffer", h.TransferBuffer), ("offset", c.c_uint32),
                ("pixels_per_row", c.c_uint32), ("rows_per_layer", c.c_uint32)]


class TextureLocation(c.Structure):
    _fields_ = [("texture", h.Texture), *((name, c.c_uint32) for name in ("mip_level", "layer", "x", "y", "z"))]


class TextureRegion(c.Structure):
    _fields_ = [("texture", h.Texture),
                *((name, c.c_uint32) for name in ("mip_level", "layer", "x", "y", "z", "w", "h", "d"))]


class SamplerCreateInfo(c.Structure):
    _fields_ = [
        ("min_filter", c.c_int), ("mag_filter", c.c_int), ("mipmap_mode", c.c_int),
        ("address_mode_u", c.c_int), ("address_mode_v", c.c_int), ("address_mode_w", c.c_int),
        ("mip_lod_bias", c.c_float), ("max_anisotropy", c.c_float), ("compare_op", c.c_int),
        ("min_lod", c.c_float), ("max_lod", c.c_float), ("enable_anisotropy", c.c_bool),
        ("enable_compare", c.c_bool), ("padding", c.c_uint8 * 2), ("props", c.c_uint32),
    ]


class TextureSamplerBinding(c.Structure):
    _fields_ = [("texture", h.Texture), ("sampler", h.Sampler)]


class VertexBufferDescription(c.Structure):
    _fields_ = [
        ("slot", c.c_uint32),
        ("pitch", c.c_uint32),
        ("input_rate", c.c_int),
        ("instance_step_rate", c.c_uint32),
    ]


class VertexAttribute(c.Structure):
    _fields_ = [
        ("location", c.c_uint32),
        ("buffer_slot", c.c_uint32),
        ("format", c.c_int),
        ("offset", c.c_uint32),
    ]


class VertexInputState(c.Structure):
    _fields_ = [
        ("vertex_buffer_descriptions", c.POINTER(VertexBufferDescription)),
        ("num_vertex_buffers", c.c_uint32),
        ("vertex_attributes", c.POINTER(VertexAttribute)),
        ("num_vertex_attributes", c.c_uint32),
    ]


class StencilOpState(c.Structure):
    _fields_ = [
        ("fail_op", c.c_int),
        ("pass_op", c.c_int),
        ("depth_fail_op", c.c_int),
        ("compare_op", c.c_int),
    ]


class ColorTargetBlendState(c.Structure):
    _fields_ = [
        ("src_color_blendfactor", c.c_int),
        ("dst_color_blendfactor", c.c_int),
        ("color_blend_op", c.c_int),
        ("src_alpha_blendfactor", c.c_int),
        ("dst_alpha_blendfactor", c.c_int),
        ("alpha_blend_op", c.c_int),
        ("color_write_mask", c.c_uint8),
        ("enable_blend", c.c_bool),
        ("enable_color_write_mask", c.c_bool),
        ("padding1", c.c_uint8),
        ("padding2", c.c_uint8),
    ]


class ShaderCreateInfo(c.Structure):
    _fields_ = [
        ("code_size", c.c_size_t),
        ("code", c.c_void_p),
        ("entrypoint", c.c_char_p),
        ("format", c.c_uint32),
        ("stage", c.c_int),
        ("num_samplers", c.c_uint32),
        ("num_storage_textures", c.c_uint32),
        ("num_storage_buffers", c.c_uint32),
        ("num_uniform_buffers", c.c_uint32),
        ("props", c.c_uint32),
    ]


class TextureCreateInfo(c.Structure):
    _fields_ = [
        ("type", c.c_int),
        ("format", c.c_int),
        ("usage", c.c_uint32),
        ("width", c.c_uint32),
        ("height", c.c_uint32),
        ("layer_count_or_depth", c.c_uint32),
        ("num_levels", c.c_uint32),
        ("sample_count", c.c_int),
        ("props", c.c_uint32),
    ]


class BufferCreateInfo(c.Structure):
    _fields_ = [
        ("usage", c.c_uint32),
        ("size", c.c_uint32),
        ("props", c.c_uint32),
    ]


class TransferBufferCreateInfo(c.Structure):
    _fields_ = [
        ("usage", c.c_int),
        ("size", c.c_uint32),
        ("props", c.c_uint32),
    ]


class RasterizerState(c.Structure):
    _fields_ = [
        ("fill_mode", c.c_int),
        ("cull_mode", c.c_int),
        ("front_face", c.c_int),
        ("depth_bias_constant_factor", c.c_float),
        ("depth_bias_clamp", c.c_float),
        ("depth_bias_slope_factor", c.c_float),
        ("enable_depth_bias", c.c_bool),
        ("enable_depth_clip", c.c_bool),
        ("padding1", c.c_uint8),
        ("padding2", c.c_uint8),
    ]


class MultisampleState(c.Structure):
    _fields_ = [
        ("sample_count", c.c_int),
        ("sample_mask", c.c_uint32),
        ("enable_mask", c.c_bool),
        ("enable_alpha_to_coverage", c.c_bool),
        ("padding2", c.c_uint8),
        ("padding3", c.c_uint8),
    ]


class DepthStencilState(c.Structure):
    _fields_ = [
        ("compare_op", c.c_int),
        ("back_stencil_state", StencilOpState),
        ("front_stencil_state", StencilOpState),
        ("compare_mask", c.c_uint8),
        ("write_mask", c.c_uint8),
        ("enable_depth_test", c.c_bool),
        ("enable_depth_write", c.c_bool),
        ("enable_stencil_test", c.c_bool),
        ("padding1", c.c_uint8),
        ("padding2", c.c_uint8),
        ("padding3", c.c_uint8),
    ]


class ColorTargetDescription(c.Structure):
    _fields_ = [
        ("format", c.c_int),
        ("blend_state", ColorTargetBlendState),
    ]


class GraphicsPipelineTargetInfo(c.Structure):
    _fields_ = [
        ("color_target_descriptions", c.POINTER(ColorTargetDescription)),
        ("num_color_targets", c.c_uint32),
        ("depth_stencil_format", c.c_int),
        ("has_depth_stencil_target", c.c_bool),
        ("padding1", c.c_uint8),
        ("padding2", c.c_uint8),
        ("padding3", c.c_uint8),
    ]


class GraphicsPipelineCreateInfo(c.Structure):
    _fields_ = [
        ("vertex_shader", h.Shader),
        ("fragment_shader", h.Shader),
        ("vertex_input_state", VertexInputState),
        ("primitive_type", c.c_int),
        ("rasterizer_state", RasterizerState),
        ("multisample_state", MultisampleState),
        ("depth_stencil_state", DepthStencilState),
        ("target_info", GraphicsPipelineTargetInfo),
        ("props", c.c_uint32),
    ]


class DepthStencilTargetInfo(c.Structure):
    _fields_ = [
        ("texture", h.Texture),
        ("clear_depth", c.c_float),
        ("load_op", c.c_int),
        ("store_op", c.c_int),
        ("stencil_load_op", c.c_int),
        ("stencil_store_op", c.c_int),
        ("cycle", c.c_bool),
        ("clear_stencil", c.c_uint8),
        ("mip_level", c.c_uint8),
        ("layer", c.c_uint8),
    ]


class BufferBinding(c.Structure):
    _fields_ = [
        ("buffer", h.Buffer),
        ("offset", c.c_uint32),
    ]
