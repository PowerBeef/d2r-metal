// Validate both content axes against MetalFX temporal scaling limits before encoding.
#pragma once
#include <math.h>
#include <stddef.h>

typedef struct { float min_scale, max_scale; } nvn_mfx_range;

static inline int nvn_mfx_temporal_range(size_t aw, size_t ah, size_t cw, size_t ch,
                                         size_t ow, size_t oh, float minimum, float maximum,
                                         nvn_mfx_range *out) {
    if (!cw || !ch || cw > aw || ch > ah || !ow || !oh ||
        !(minimum > 0 && minimum <= maximum && isfinite(maximum))) return 0;
    float x = (float)ow / cw, y = (float)oh / ch;
    if (fminf(x, y) < minimum || fmaxf(x, y) > maximum) return 0;
    // A dynamic-resolution step can use any smaller region of the same
    // allocation. Keep the descriptor valid even at the 75% bottom step.
    out->min_scale = fmaxf(minimum, fminf((float)ow / aw, (float)oh / ah));
    out->max_scale = maximum;
    return 1;
}
