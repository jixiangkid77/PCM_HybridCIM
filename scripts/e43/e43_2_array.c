/* The layer of e43_array.c with converters that are not ideal: noise at the input of every conversion and a fixed offset of every column,
   both in steps of the converter. Columns without a programmed cell are not converted.

   noise  rms of the noise, normal, new for every conversion
   offset [sign][digit][tile][out]: offset of every column
   seed   start of the generator that picks the place in the table of normal values
   table  2^20 + 4096 normal values
   All other arguments as in e43_array.c; full scale and levels must be given. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define SUB 64
#define PAD(n) (((n) + 15) / 16 * 16)

void layer_noisy(int K, int n, long M, const int8_t *v, const float *g, const uint8_t *used, const float *fs, float levels, float noise,
                 const float *offset, uint64_t seed, const float *table, float *out)
{
    int np = PAD(n), P = 8 * np, Q = (K + 3) / 4, T = (K + SUB - 1) / SUB;
    float *lut = aligned_alloc(64, sizeof(float) * Q * 16 * P), *up = aligned_alloc(64, sizeof(float) * 3 * T * P), *dn = up + (long)T * P, *of = dn + (long)T * P;
    float x[1024] __attribute__((aligned(64))), r[1024] __attribute__((aligned(64)));      /* sign, digit, output */
    memset(lut, 0, sizeof(float) * Q * 16 * P);
    memset(up, 0, sizeof(float) * 3 * T * P);
    for (int p = 0; p < 8; p++) {
        for (int k = 0; k < K; k++) for (int b = 1; b < 16; b++) if (b >> (k & 3) & 1) {
            float *t = lut + ((long)(k / 4) * 16 + b) * P + p * np;
            const float *c = g + ((long)p * K + k) * n;
            for (int o = 0; o < n; o++) t[o] += c[o];
        }
        for (int t = 0; t < T; t++) {
            float f = fs[(p & 3) * T + t];
            for (int o = 0; o < n && f > 0; o++) if (used[((long)p * T + t) * n + o]) {
                long i = (long)t * P + p * np + o;
                up[i] = levels / f;
                dn[i] = f / levels;                                     /* stays 0 where no cell is programmed */
                of[i] = offset[((long)p * T + t) * n + o];
            }
        }
    }
    uint64_t s = seed | 1;
    for (long m = 0; m < M; m++) {
        const int8_t *a = v + m * K;
        memset(r, 0, sizeof(float) * P);
        for (int i = 0; i < 8; i++) {
            float bw = i == 7 ? -128.0f : (float)(1 << i);
            for (int t = 0; t < T; t++) {
                int any = 0;
                memset(x, 0, sizeof(float) * P);
                for (int q = t * SUB / 4; q < Q && q < (t + 1) * SUB / 4; q++) {
                    int w = 0;
                    for (int k = 0; k < 4 && 4 * q + k < K; k++) w |= (((uint8_t)a[4 * q + k] >> i) & 1) << k;
                    if (!w) continue;
                    any = 1;
                    const float *c = lut + ((long)q * 16 + w) * P;
                    for (int o = 0; o < P; o++) x[o] += c[o];
                }
                if (!any) continue;                                     /* no row is on: no conversion */
                s ^= s << 13; s ^= s >> 7; s ^= s << 17;
                const float *u = up + (long)t * P, *w = dn + (long)t * P, *f = of + (long)t * P, *e = table + (s >> 44);
                for (int o = 0; o < P; o++) {
                    float z = nearbyintf(x[o] * u[o] + f[o] + noise * e[o]);
                    z = z < 0 ? 0 : z > levels ? levels : z;
                    r[o] += bw * w[o] * z;
                }
            }
        }
        for (int o = 0; o < n; o++) {
            float y = 0;
            for (int d = 0; d < 4; d++) y += (float)(1 << 2 * d) * (r[d * np + o] - r[(4 + d) * np + o]);
            out[m * n + o] = y;
        }
    }
    free(lut);
    free(up);
}
