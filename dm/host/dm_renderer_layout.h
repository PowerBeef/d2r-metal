// Renderer fields in 3.4.95035. The configuration and dimensions moved by different amounts.
#pragma once

enum {
    RENDERER_GLOBAL = 0x31e7848,
    RENDERER_CONFIG = 0x660c,
    RENDERER_GAMMA = 0x6618,
    RENDERER_AA = 0x662c,
    RENDERER_SHARPEN = 0x6630,
    RENDERER_TERRAIN = 0x663a,
    RENDERER_SCALE = 0x66bc,
    RENDERER_STENCIL = 0x66cc,
    RENDERER_DETAIL = 0x66d4,
    RENDERER_RENDER_WIDTH = 0xee98,
    RENDERER_RENDER_HEIGHT = 0xee9c,
    RENDERER_OUTPUT_WIDTH = 0xeea8,
    RENDERER_OUTPUT_HEIGHT = 0xeeac,
    RENDERER_CONFIG_SIZE = 0xd5
};
_Static_assert(RENDERER_SHARPEN - RENDERER_CONFIG == 36 && RENDERER_GAMMA - RENDERER_CONFIG == 12,
               "The sharpening control must leave the gamma setting alone");
_Static_assert(RENDERER_OUTPUT_WIDTH - RENDERER_RENDER_WIDTH == 16, "Unexpected dimension pair spacing");
