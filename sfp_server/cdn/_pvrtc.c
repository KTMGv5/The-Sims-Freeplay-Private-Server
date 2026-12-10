/*
 * Clean-room PVRTC1 4bpp encoder for The Sims FreePlay v5.26.1 (iOS PowerVR SGX).
 *
 * Implements the standard PVRTC1 4bpp (GL_COMPRESSED_RGB_PVRTC_4BPPV1_IMG /
 * GL_COMPRESSED_RGBA_PVRTC_4BPPV1_IMG) bilinear low-frequency signal modulation
 * format:
 *   - 4x4 pixel blocks stored in Morton (Z-order, Y in even bits, X in odd bits)
 *   - 64-bit word per block: [u32 modulation_bits][u32 color_word]
 *   - Principal-axis initial endpoints + iterative bilinear 2x2 least-squares
 *     endpoint refinement + optional mode-1 punchthrough alpha optimization.
 *
 * Build:
 *   gcc -O3 -march=native -shared -fPIC -o _pvrtc.so _pvrtc.c -lm
 */

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

/* Unsigned 32-bit FNV-1 hash (multiply then XOR), matching Firemonkeys SBIN chunk CRCs. */
uint32_t fnv1_32_buf(const uint8_t *data, size_t len) {
    uint32_t h = 0x811C9DC5u;
    if (!data) return h;
    for (size_t i = 0; i < len; i++) {
        h = (h * 0x01000193u) ^ (uint32_t)data[i];
    }
    return h;
}

/* Auto-detecting RGBA8888 premultiplication matching converter._ensure_premultiplied_rgba. */
void premultiply_rgba_buf(const uint8_t *src, uint8_t *dst, size_t npixels) {
    if (!src || !dst || npixels == 0) return;
    int needs_premul = 0;
    for (size_t i = 0; i < npixels; i++) {
        const uint8_t *p = src + i * 4;
        uint8_t a = p[3];
        if (a > 0 && a < 255 && (p[0] > a + 2 || p[1] > a + 2 || p[2] > a + 2)) {
            needs_premul = 1;
            break;
        }
    }
    if (needs_premul) {
        for (size_t i = 0; i < npixels; i++) {
            const uint8_t *p = src + i * 4;
            uint8_t *q = dst + i * 4;
            uint8_t a = p[3];
            if (a == 0) {
                q[0] = 0; q[1] = 0; q[2] = 0; q[3] = 0;
            } else if (a == 255) {
                q[0] = p[0]; q[1] = p[1]; q[2] = p[2]; q[3] = 255;
            } else {
                q[0] = (uint8_t)(((uint32_t)p[0] * a + 127u) / 255u);
                q[1] = (uint8_t)(((uint32_t)p[1] * a + 127u) / 255u);
                q[2] = (uint8_t)(((uint32_t)p[2] * a + 127u) / 255u);
                q[3] = a;
            }
        }
    } else {
        for (size_t i = 0; i < npixels; i++) {
            const uint8_t *p = src + i * 4;
            uint8_t *q = dst + i * 4;
            uint8_t a = p[3];
            if (a == 0) {
                q[0] = 0; q[1] = 0; q[2] = 0; q[3] = 0;
            } else if (a == 255) {
                q[0] = p[0]; q[1] = p[1]; q[2] = p[2]; q[3] = 255;
            } else {
                q[0] = p[0] > a ? a : p[0];
                q[1] = p[1] > a ? a : p[1];
                q[2] = p[2] > a ? a : p[2];
                q[3] = a;
            }
        }
    }
}

static inline int clampi(int v, int lo, int hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline int round_u8_f(float x) {
    int v = x >= 0.0f ? (int)(x + 0.5f) : (int)(x - 0.5f);
    return v < 0 ? 0 : (v > 255 ? 255 : v);
}

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

/* Morton index: PVRTC1 interleaves Y in even bits (0,2,4...) and X in odd bits (1,3,5...). */
static inline uint32_t morton_index(uint32_t x, uint32_t y) {
    uint32_t idx = 0;
    uint32_t bit = 0;
    while (x | y) {
        idx |= ((y & 1u) << (bit * 2u)) | ((x & 1u) << (bit * 2u + 1u));
        x >>= 1;
        y >>= 1;
        bit++;
    }
    return idx;
}

/* Decode packed 15-bit Color A (bits 1..15 of color_word) to RGBA8888 (0..255). */
static inline void decode_color_a(uint32_t ca15, uint8_t out[4]) {
    if (ca15 & 0x4000u) {
        /* Opaque RGB554: [1][R5:9..13][G5:4..8][B4:0..3] */
        uint32_t r = (ca15 >> 9) & 0x1Fu;
        uint32_t g = (ca15 >> 4) & 0x1Fu;
        uint32_t b4 = (ca15 >> 0) & 0x0Fu;
        uint32_t b5 = (b4 << 1) | (b4 >> 3);
        out[0] = (uint8_t)((r << 3) | (r >> 2));
        out[1] = (uint8_t)((g << 3) | (g >> 2));
        out[2] = (uint8_t)((b5 << 3) | (b5 >> 2));
        out[3] = 255u;
    } else {
        /* Translucent ARGB3443: [0][A3:11..13][R4:7..10][G4:3..6][B3:0..2] */
        uint32_t a3 = (ca15 >> 11) & 0x07u;
        uint32_t r = (ca15 >> 7) & 0x0Fu;
        uint32_t g = (ca15 >> 3) & 0x0Fu;
        uint32_t b3 = (ca15 >> 0) & 0x07u;
        uint32_t b4 = (b3 << 1) | (b3 >> 2);
        out[0] = (uint8_t)((r << 4) | r);
        out[1] = (uint8_t)((g << 4) | g);
        out[2] = (uint8_t)((b4 << 4) | b4);
        out[3] = (uint8_t)(a3 * 34u);
    }
}

/* Decode packed 16-bit Color B (bits 16..31 of color_word) to RGBA8888 (0..255). */
static inline void decode_color_b(uint32_t cb16, uint8_t out[4]) {
    if (cb16 & 0x8000u) {
        /* Opaque RGB555: [1][R5:10..14][G5:5..9][B5:0..4] */
        uint32_t r = (cb16 >> 10) & 0x1Fu;
        uint32_t g = (cb16 >> 5) & 0x1Fu;
        uint32_t b = (cb16 >> 0) & 0x1Fu;
        out[0] = (uint8_t)((r << 3) | (r >> 2));
        out[1] = (uint8_t)((g << 3) | (g >> 2));
        out[2] = (uint8_t)((b << 3) | (b >> 2));
        out[3] = 255u;
    } else {
        /* Translucent ARGB3444: [0][A3:12..14][R4:8..11][G4:4..7][B4:0..3] */
        uint32_t a3 = (cb16 >> 12) & 0x07u;
        uint32_t r = (cb16 >> 8) & 0x0Fu;
        uint32_t g = (cb16 >> 4) & 0x0Fu;
        uint32_t b = (cb16 >> 0) & 0x0Fu;
        out[0] = (uint8_t)((r << 4) | r);
        out[1] = (uint8_t)((g << 4) | g);
        out[2] = (uint8_t)((b << 4) | b);
        out[3] = (uint8_t)(a3 * 34u);
    }
}

static inline uint32_t encode_color_a(float r, float g, float b, float a, int allow_alpha) {
    int ri = round_u8_f(r);
    int gi = round_u8_f(g);
    int bi = round_u8_f(b);
    int ai = round_u8_f(a);
    if (!allow_alpha || ai >= 247) {
        uint32_t r5 = (uint32_t)((ri * 31 + 127) / 255);
        uint32_t g5 = (uint32_t)((gi * 31 + 127) / 255);
        uint32_t b4 = (uint32_t)((bi * 15 + 127) / 255);
        return 0x4000u | (r5 << 9) | (g5 << 4) | b4;
    } else {
        uint32_t a3 = (uint32_t)clampi((ai + 17) / 34, 0, 7);
        uint32_t r4 = (uint32_t)((ri * 15 + 127) / 255);
        uint32_t g4 = (uint32_t)((gi * 15 + 127) / 255);
        uint32_t b3 = (uint32_t)((bi * 7 + 127) / 255);
        return (a3 << 11) | (r4 << 7) | (g4 << 3) | b3;
    }
}

static inline uint32_t encode_color_b(float r, float g, float b, float a, int allow_alpha) {
    int ri = round_u8_f(r);
    int gi = round_u8_f(g);
    int bi = round_u8_f(b);
    int ai = round_u8_f(a);
    if (!allow_alpha || ai >= 247) {
        uint32_t r5 = (uint32_t)((ri * 31 + 127) / 255);
        uint32_t g5 = (uint32_t)((gi * 31 + 127) / 255);
        uint32_t b5 = (uint32_t)((bi * 31 + 127) / 255);
        return 0x8000u | (r5 << 10) | (g5 << 5) | b5;
    } else {
        uint32_t a3 = (uint32_t)clampi((ai + 17) / 34, 0, 7);
        uint32_t r4 = (uint32_t)((ri * 15 + 127) / 255);
        uint32_t g4 = (uint32_t)((gi * 15 + 127) / 255);
        uint32_t b4 = (uint32_t)((bi * 15 + 127) / 255);
        return (a3 << 12) | (r4 << 8) | (g4 << 4) | b4;
    }
}

static inline float dist4(const float a[4], const uint8_t b[4], int use_alpha) {
    float dr = a[0] - (float)b[0];
    float dg = a[1] - (float)b[1];
    float db = a[2] - (float)b[2];
    float d = dr * dr + dg * dg + db * db;
    if (use_alpha) {
        float da = a[3] - (float)b[3];
        d += da * da * 2.0f;
    }
    return d;
}

static void build_bilinear_plane(
    const float *plane,
    int bw, int bh,
    int width, int height,
    float *up
) {
    for (int y = 0; y < height; y++) {
        int ym = y - 2;
        int by0 = (ym >> 2) & (bh - 1);
        int by1 = (by0 + 1) & (bh - 1);
        int fy = ym & 3;
        float wy0 = (float)(4 - fy) * 0.25f;
        float wy1 = (float)fy * 0.25f;

        float *row_out = up + (size_t)y * width * 4;
        for (int bx0 = 0; bx0 < bw; bx0++) {
            int bx1 = (bx0 + 1) & (bw - 1);
            const float *p00 = plane + ((by0 * bw + bx0) << 2);
            const float *p10 = plane + ((by0 * bw + bx1) << 2);
            const float *p01 = plane + ((by1 * bw + bx0) << 2);
            const float *p11 = plane + ((by1 * bw + bx1) << 2);

            float v0[4], dv[4];
            for (int c = 0; c < 4; c++) {
                float left = wy0 * p00[c] + wy1 * p01[c];
                float right = wy0 * p10[c] + wy1 * p11[c];
                v0[c] = left;
                dv[c] = (right - left) * 0.25f;
            }
            for (int fx = 0; fx < 4; fx++) {
                int x = (bx0 * 4 + 2 + fx) & (width - 1);
                float *dst = row_out + x * 4;
                dst[0] = v0[0] + (float)fx * dv[0];
                dst[1] = v0[1] + (float)fx * dv[1];
                dst[2] = v0[2] + (float)fx * dv[2];
                dst[3] = v0[3] + (float)fx * dv[3];
            }
        }
    }
}

static inline uint32_t pick_mod_1d(
    const float a_up[4],
    const float b_up[4],
    const uint8_t px[4],
    int use_alpha
) {
    float d0 = b_up[0] - a_up[0];
    float d1 = b_up[1] - a_up[1];
    float d2 = b_up[2] - a_up[2];
    float d3 = use_alpha ? (b_up[3] - a_up[3]) : 0.0f;
    float den = d0 * d0 + d1 * d1 + d2 * d2 + (use_alpha ? 2.0f * d3 * d3 : 0.0f);
    if (den <= 1e-6f) {
        return 0u;
    }
    float num = ((float)px[0] - a_up[0]) * d0
              + ((float)px[1] - a_up[1]) * d1
              + ((float)px[2] - a_up[2]) * d2
              + (use_alpha ? 2.0f * ((float)px[3] - a_up[3]) * d3 : 0.0f);
    float proj = num / den;
    if (proj < 0.1875f) return 0u;
    if (proj < 0.5000f) return 1u;
    if (proj < 0.8125f) return 2u;
    return 3u;
}

/*
 * Encode an RGBA8888 image (square, width == height, power of 2 >= 8) into PVRTC1 4bpp.
 *
 * rgba:      width * height * 4 bytes (top-down R,G,B,A)
 * width:     power of 2 >= 8
 * height:    must equal width (square PowerVR SGX constraint & Morton addressing)
 * has_alpha: 0 for RGB (0x7c), 1 for RGBA (0x7d)
 * out_bytes: caller-allocated buffer of (width * height) / 2 bytes
 *
 * Returns 0 on success, -1 on invalid arguments.
 */
int encode_pvrtc_4bpp(
    const uint8_t *rgba,
    int width,
    int height,
    int has_alpha,
    uint8_t *out_bytes
) {
    if (!rgba || !out_bytes || width < 8 || width != height) return -1;
    if ((width & (width - 1)) != 0) return -1;

    int bw = width >> 2;
    int bh = height >> 2;
    int nblocks = bw * bh;
    int npix = width * height;

    float *colA = (float *)malloc((size_t)nblocks * 4 * sizeof(float));
    float *colB = (float *)malloc((size_t)nblocks * 4 * sizeof(float));
    uint32_t *ca15_arr = (uint32_t *)malloc((size_t)nblocks * sizeof(uint32_t));
    uint32_t *cb16_arr = (uint32_t *)malloc((size_t)nblocks * sizeof(uint32_t));
    float *t_map = (float *)malloc((size_t)npix * sizeof(float));
    float *A_up = (float *)malloc((size_t)npix * 4 * sizeof(float));
    float *B_up = (float *)malloc((size_t)npix * 4 * sizeof(float));

    if (!colA || !colB || !ca15_arr || !cb16_arr || !t_map || !A_up || !B_up) {
        free(colA); free(colB); free(ca15_arr); free(cb16_arr);
        free(t_map); free(A_up); free(B_up);
        return -1;
    }

    /* Stage 1: Principal-axis min/max bounding box initialization per 4x4 block. */
    for (int by = 0; by < bh; by++) {
        for (int bx = 0; bx < bw; bx++) {
            float mean[4] = {0, 0, 0, 0};
            uint8_t block_px[16][4];
            int k = 0;
            for (int py = 0; py < 4; py++) {
                int y = by * 4 + py;
                for (int px = 0; px < 4; px++) {
                    int x = bx * 4 + px;
                    const uint8_t *p = rgba + (y * width + x) * 4;
                    block_px[k][0] = p[0];
                    block_px[k][1] = p[1];
                    block_px[k][2] = p[2];
                    block_px[k][3] = has_alpha ? p[3] : 255u;
                    mean[0] += (float)block_px[k][0];
                    mean[1] += (float)block_px[k][1];
                    mean[2] += (float)block_px[k][2];
                    mean[3] += (float)block_px[k][3];
                    k++;
                }
            }
            for (int c = 0; c < 4; c++) mean[c] *= (1.0f / 16.0f);

            /* Dominant axis via power iteration on 4x4 covariance (3 steps). */
            float axis[4] = {0.5f, 0.7f, 0.3f, has_alpha ? 0.5f : 0.0f};
            for (int it = 0; it < 3; it++) {
                float nxt[4] = {0, 0, 0, 0};
                for (int i = 0; i < 16; i++) {
                    float d0 = (float)block_px[i][0] - mean[0];
                    float d1 = (float)block_px[i][1] - mean[1];
                    float d2 = (float)block_px[i][2] - mean[2];
                    float d3 = has_alpha ? ((float)block_px[i][3] - mean[3]) : 0.0f;
                    float proj = d0 * axis[0] + d1 * axis[1] + d2 * axis[2] + d3 * axis[3];
                    nxt[0] += d0 * proj;
                    nxt[1] += d1 * proj;
                    nxt[2] += d2 * proj;
                    nxt[3] += d3 * proj;
                }
                float norm = sqrtf(nxt[0]*nxt[0] + nxt[1]*nxt[1] + nxt[2]*nxt[2] + nxt[3]*nxt[3]);
                if (norm > 1e-4f) {
                    float inv = 1.0f / norm;
                    axis[0] = nxt[0] * inv;
                    axis[1] = nxt[1] * inv;
                    axis[2] = nxt[2] * inv;
                    axis[3] = nxt[3] * inv;
                } else {
                    break;
                }
            }

            float min_p = 1e30f, max_p = -1e30f;
            int min_i = 0, max_i = 0;
            for (int i = 0; i < 16; i++) {
                float proj = ((float)block_px[i][0] - mean[0]) * axis[0]
                           + ((float)block_px[i][1] - mean[1]) * axis[1]
                           + ((float)block_px[i][2] - mean[2]) * axis[2]
                           + (has_alpha ? (((float)block_px[i][3] - mean[3]) * axis[3]) : 0.0f);
                if (proj < min_p) { min_p = proj; min_i = i; }
                if (proj > max_p) { max_p = proj; max_i = i; }
            }

            int bi = by * bw + bx;
            uint32_t ca = encode_color_a(block_px[min_i][0], block_px[min_i][1], block_px[min_i][2], block_px[min_i][3], has_alpha);
            uint32_t cb = encode_color_b(block_px[max_i][0], block_px[max_i][1], block_px[max_i][2], block_px[max_i][3], has_alpha);
            ca15_arr[bi] = ca;
            cb16_arr[bi] = cb;
            uint8_t da[4], db[4];
            decode_color_a(ca, da);
            decode_color_b(cb, db);
            for (int c = 0; c < 4; c++) {
                colA[bi * 4 + c] = (float)da[c];
                colB[bi * 4 + c] = (float)db[c];
            }
        }
    }

    static const float MOD_T[4] = {0.0f, 0.375f, 0.625f, 1.0f};

    /* Precompute upsampled bilinear planes once; maintained incrementally in Stage 2b. */
    build_bilinear_plane(colA, bw, bh, width, height, A_up);
    build_bilinear_plane(colB, bw, bh, width, height, B_up);

    /* Stage 2: Iterative modulation selection + bilinear 2x2 least-squares endpoint refinement. */
    int iters = (width <= 256) ? 4 : 3;
    for (int iter = 0; iter < iters; iter++) {
        /* 2a. Optimal modulation per pixel via 1D projection onto current A_up/B_up. */
        for (int pi = 0; pi < npix; pi++) {
            const float *a_up = A_up + (size_t)pi * 4;
            const float *b_up = B_up + (size_t)pi * 4;
            const uint8_t *p = rgba + (size_t)pi * 4;
            uint8_t px[4] = {p[0], p[1], p[2], has_alpha ? p[3] : 255u};
            uint32_t best_m = pick_mod_1d(a_up, b_up, px, has_alpha);
            t_map[pi] = MOD_T[best_m];
        }

        /* 2b. Gauss-Seidel bilinear 2x2 least-squares refinement of (colA, colB) per block. */
        for (int by = 0; by < bh; by++) {
            for (int bx = 0; bx < bw; bx++) {
                int bi = by * bw + bx;
                float *curA = colA + bi * 4;
                float *curB = colB + bi * 4;

                float suu = 1e-4f, suv = 0.0f, svv = 1e-4f;
                float sud[4] = {1e-4f * curA[0], 1e-4f * curA[1], 1e-4f * curA[2], 1e-4f * curA[3]};
                float svd[4] = {1e-4f * curB[0], 1e-4f * curB[1], 1e-4f * curB[2], 1e-4f * curB[3]};

                /* Support of block (bx, by) centered at (bx*4+2, by*4+2) is dx,dy in [-3..+3]. */
                int cx = bx * 4 + 2;
                int cy = by * 4 + 2;
                for (int dy = -3; dy <= 3; dy++) {
                    int wy = 4 - (dy < 0 ? -dy : dy);
                    int y = (cy + dy) & (height - 1);
                    int row_base = y * width;
                    for (int dx = -3; dx <= 3; dx++) {
                        int wx = 4 - (dx < 0 ? -dx : dx);
                        int x = (cx + dx) & (width - 1);
                        float w = (float)(wx * wy) * 0.0625f;

                        int pi = row_base + x;
                        const float *a_up = A_up + (size_t)pi * 4;
                        const float *b_up = B_up + (size_t)pi * 4;

                        float t = t_map[pi];
                        float s = 1.0f - t;
                        float u = w * s;
                        float v = w * t;

                        suu += u * u;
                        suv += u * v;
                        svv += v * v;

                        const uint8_t *p = rgba + (size_t)pi * 4;
                        float px[4] = {(float)p[0], (float)p[1], (float)p[2], has_alpha ? (float)p[3] : 255.0f};
                        for (int c = 0; c < 4; c++) {
                            float other = s * (a_up[c] - w * curA[c]) + t * (b_up[c] - w * curB[c]);
                            float d = px[c] - other;
                            sud[c] += u * d;
                            svd[c] += v * d;
                        }
                    }
                }

                float det = suu * svv - suv * suv;
                if (det > 1e-6f) {
                    float inv_det = 1.0f / det;
                    float newA[4], newB[4];
                    for (int c = 0; c < 4; c++) {
                        newA[c] = clampf((svv * sud[c] - suv * svd[c]) * inv_det, 0.0f, 255.0f);
                        newB[c] = clampf((suu * svd[c] - suv * sud[c]) * inv_det, 0.0f, 255.0f);
                    }
                    uint32_t ca = encode_color_a(newA[0], newA[1], newA[2], newA[3], has_alpha);
                    uint32_t cb = encode_color_b(newB[0], newB[1], newB[2], newB[3], has_alpha);
                    ca15_arr[bi] = ca;
                    cb16_arr[bi] = cb;
                    uint8_t da[4], db[4];
                    decode_color_a(ca, da);
                    decode_color_b(cb, db);

                    float dA[4] = {
                        (float)da[0] - curA[0], (float)da[1] - curA[1],
                        (float)da[2] - curA[2], (float)da[3] - curA[3]
                    };
                    float dB[4] = {
                        (float)db[0] - curB[0], (float)db[1] - curB[1],
                        (float)db[2] - curB[2], (float)db[3] - curB[3]
                    };
                    if (dA[0] != 0.0f || dA[1] != 0.0f || dA[2] != 0.0f || dA[3] != 0.0f ||
                        dB[0] != 0.0f || dB[1] != 0.0f || dB[2] != 0.0f || dB[3] != 0.0f) {
                        for (int c = 0; c < 4; c++) {
                            curA[c] = (float)da[c];
                            curB[c] = (float)db[c];
                        }
                        for (int dy = -3; dy <= 3; dy++) {
                            int wy = 4 - (dy < 0 ? -dy : dy);
                            int y = (cy + dy) & (height - 1);
                            int row_base = y * width;
                            for (int dx = -3; dx <= 3; dx++) {
                                int wx = 4 - (dx < 0 ? -dx : dx);
                                int x = (cx + dx) & (width - 1);
                                float w = (float)(wx * wy) * 0.0625f;
                                size_t off4 = (size_t)(row_base + x) * 4;
                                float *a_up = A_up + off4;
                                float *b_up = B_up + off4;
                                for (int c = 0; c < 4; c++) {
                                    a_up[c] += w * dA[c];
                                    b_up[c] += w * dB[c];
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    /* Stage 3: Final modulation pass + optional mode-1 punchthrough check per block + Morton emit. */
    for (int by = 0; by < bh; by++) {
        for (int bx = 0; bx < bw; bx++) {
            int bi = by * bw + bx;
            uint32_t mod0 = 0;
            float err0 = 0.0f;
            int has_zero_alpha = 0;

            for (int py = 0; py < 4; py++) {
                int y = by * 4 + py;
                int row_base = y * width;
                for (int px_i = 0; px_i < 4; px_i++) {
                    int x = bx * 4 + px_i;
                    size_t pi = (size_t)(row_base + x);
                    const float *a_up = A_up + pi * 4;
                    const float *b_up = B_up + pi * 4;
                    const uint8_t *p = rgba + pi * 4;
                    uint8_t px[4] = {p[0], p[1], p[2], has_alpha ? p[3] : 255u};
                    if (has_alpha && px[3] < 32) has_zero_alpha = 1;

                    uint32_t best_m = pick_mod_1d(a_up, b_up, px, has_alpha);
                    if (has_alpha) {
                        float t = MOD_T[best_m];
                        float s = 1.0f - t;
                        float cand[4] = {
                            s * a_up[0] + t * b_up[0],
                            s * a_up[1] + t * b_up[1],
                            s * a_up[2] + t * b_up[2],
                            s * a_up[3] + t * b_up[3]
                        };
                        err0 += dist4(cand, px, 1);
                    }
                    mod0 |= (best_m << ((py * 4 + px_i) * 2));
                }
            }

            uint32_t best_mod = mod0;
            uint32_t best_mode = 0;

            /* Mode 1 punchthrough check for cutout alpha blocks (m=0:A, m=1:avg, m=2:avg w/A=0, m=3:B). */
            if (has_alpha && has_zero_alpha) {
                uint32_t mod1 = 0;
                float err1 = 0.0f;
                for (int py = 0; py < 4; py++) {
                    int y = by * 4 + py;
                    int row_base = y * width;
                    for (int px_i = 0; px_i < 4; px_i++) {
                        int x = bx * 4 + px_i;
                        size_t pi = (size_t)(row_base + x);
                        const float *a_up = A_up + pi * 4;
                        const float *b_up = B_up + pi * 4;
                        const uint8_t *p = rgba + pi * 4;
                        uint8_t px[4] = {p[0], p[1], p[2], p[3]};

                        float cands[4][4] = {
                            {a_up[0], a_up[1], a_up[2], a_up[3]},
                            {0.5f*(a_up[0]+b_up[0]), 0.5f*(a_up[1]+b_up[1]), 0.5f*(a_up[2]+b_up[2]), 0.5f*(a_up[3]+b_up[3])},
                            {0.5f*(a_up[0]+b_up[0]), 0.5f*(a_up[1]+b_up[1]), 0.5f*(a_up[2]+b_up[2]), 0.0f},
                            {b_up[0], b_up[1], b_up[2], b_up[3]}
                        };
                        float best_e = 1e30f;
                        uint32_t best_m = 0;
                        for (uint32_t m = 0; m < 4; m++) {
                            float e = dist4(cands[m], px, 1);
                            if (e < best_e) {
                                best_e = e;
                                best_m = m;
                            }
                        }
                        err1 += best_e;
                        mod1 |= (best_m << ((py * 4 + px_i) * 2));
                    }
                }
                if (err1 < err0) {
                    best_mod = mod1;
                    best_mode = 1;
                }
            }

            uint32_t color_word = best_mode | (ca15_arr[bi] << 1) | (cb16_arr[bi] << 16);
            uint32_t m_idx = morton_index((uint32_t)bx, (uint32_t)by);
            uint8_t *dst = out_bytes + (size_t)m_idx * 8;
            dst[0] = (uint8_t)(best_mod & 0xFFu);
            dst[1] = (uint8_t)((best_mod >> 8) & 0xFFu);
            dst[2] = (uint8_t)((best_mod >> 16) & 0xFFu);
            dst[3] = (uint8_t)((best_mod >> 24) & 0xFFu);
            dst[4] = (uint8_t)(color_word & 0xFFu);
            dst[5] = (uint8_t)((color_word >> 8) & 0xFFu);
            dst[6] = (uint8_t)((color_word >> 16) & 0xFFu);
            dst[7] = (uint8_t)((color_word >> 24) & 0xFFu);
        }
    }

    free(colA); free(colB); free(ca15_arr); free(cb16_arr);
    free(t_map); free(A_up); free(B_up);
    return 0;
}
