/* One layer of LeNet-5 on the crossbar with its converters, as in scripts/colab/lenet_pre_package/imc_torch.py: activations of 8 bits
   one bit at a time, 64 rows per subarray, four cells of 2 bits per weight, separate columns for positive and negative weights, one
   conversion per bit, digit, sign and subarray. The sums of four rows come from tables of their 16 values.

   v     activations, M columns of K bytes (two's complement)
   g     conductances [sign][digit][K][out] in level spacings, 0 for protected weights
   used  [sign][digit][tile][out]: 1 where the column holds a programmed cell; only these columns set a full scale
   fs    full scale [digit][tile] in level spacings; levels: 2^bits - 1, or 0 for no conversion
   top   if not NULL: the largest partial sum of every digit on columns in use
   out   sum over bits, digits and subarrays, M columns of `n` values */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define SUB 64
#define PAD(n) (((n) + 15) / 16 * 16)

void layer(int K, int n, long M, const int8_t *v, const float *g, const uint8_t *used, const float *fs, float levels, float *top, float *out)
{
    int np = PAD(n), P = 8 * np, Q = (K + 3) / 4, T = (K + SUB - 1) / SUB;
    float *lut = aligned_alloc(64, sizeof(float) * Q * 16 * P), *up = aligned_alloc(64, sizeof(float) * 2 * T * P), *dn = up + (long)T * P;
    float x[1024] __attribute__((aligned(64))), r[1024] __attribute__((aligned(64)));      /* sign, digit, output */
    memset(lut, 0, sizeof(float) * Q * 16 * P);
    memset(up, 0, sizeof(float) * 2 * T * P);
    for (int p = 0; p < 8; p++) {
        for (int k = 0; k < K; k++) for (int b = 1; b < 16; b++) if (b >> (k & 3) & 1) {
            float *t = lut + ((long)(k / 4) * 16 + b) * P + p * np;
            const float *c = g + ((long)p * K + k) * n;
            for (int o = 0; o < n; o++) t[o] += c[o];
        }
        for (int t = 0; t < T; t++) {
            float f = fs[(p & 3) * T + t];
            if (levels > 0 && f > 0) for (int o = 0; o < np; o++) { up[(long)t * P + p * np + o] = levels / f; dn[(long)t * P + p * np + o] = f / levels; }
        }
    }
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
                if (!any) continue;
                if (top) for (int p = 0; p < 8; p++) for (int o = 0; o < n; o++)
                    if (used[((long)p * T + t) * n + o] && x[p * np + o] > top[p & 3]) top[p & 3] = x[p * np + o];
                if (levels > 0) {
                    const float *u = up + (long)t * P, *w = dn + (long)t * P;
                    for (int o = 0; o < P; o++) {
                        float z = nearbyintf(x[o] * u[o]);
                        z = z < 0 ? 0 : z > levels ? levels : z;
                        r[o] += bw * w[o] * z;
                    }
                } else for (int o = 0; o < P; o++) r[o] += bw * x[o];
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
