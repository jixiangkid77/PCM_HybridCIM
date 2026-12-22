P2R-E35  Ten seeds for the knife-edge budget decisions of E33 (E35a) and drift with the accelerator's 5-bit
         converter (E35b, E35c) on ResNet-50 (Colab runs of 2026-12-19 and 2026-12-20)
===================================================================================================================
Code     : scripts/colab/e35/ (e35_plan.py, e35_resnet.py, e35_analyze.py). Each notebook embeds, with SHA-256, the exact
           code it ran: E35a_seeds_Colab.ipynb (version 2), E35b_adc_Colab.ipynb, E35c_adc_Colab.ipynb.

a_seeds_v2/  E35a version 2, one session (2026-12-19 14:36-17:17 UTC), on E32's GPU type
           Why version 2: version 1 required that three of E32's cells (seed 100) be reproduced image for image in a
           new session. With the same GPU type and software versions as E32, they differ from E32's stored cells in
           50, 34 and 54 of 5,000 images (accuracy within 0.16 point), while seed 100 and the other seeds of the same
           cell differ in 74-630 images: the draws are the same and the software environment of the runtime rounds
           differently. Version 2 recomputes seeds 100-104 of every extended cell in its own session (the bridge), so
           the ten seeds of a cell come from one environment, and these seeds against E32's stored cells give the
           effect of the environment.
           e35_seeds_v2.jsonl        362 evaluations: check 3, seeds 200 (seeds 105-109 of the extended cells, and the
                                     30 % rungs at 3e7 s with seeds 100-104), bridge 159 (seeds 100-104 of the extended
                                     cells); ideal readout, 5,000 images
           sessions_seeds/20261219_143948/   check cells and self-test of the session
           analysis_seeds_v2/        python3 scripts/colab/e35/e35_analyze.py --e32 reports/e32/set_a/e32.jsonl
                                       --seeds reports/e35/a_seeds_v2/e35_seeds_v2.jsonl --out reports/e35/a_seeds_v2/analysis_seeds_v2
           Checks    : check cells against E32: 50/34/54 images (the same as in version 1); the same cells computed by
                       two processes of the session: 0 images differ; bridge cells against E32 at the same seed: 28-62
                       images; effect of the environment on the drift loss over 23 cells: mean +0.009 point, range
                       -0.24 to +0.16
           Decisions : smallest budget within one point (interval rule / mean rule), E33 -> ten seeds. Layer-aware at
                       1e6 s: spread 0.012 10/5 -> 5/5; spread 0.016 30/10 -> 20/10; spread 0.03 >50/50 -> 50/50; IBM
                       quarter window 50/20 -> 30/20; IBM half window 10/5 unchanged. At 3e7 s: spread 0.016 50/20 ->
                       30/20. Uniform: M2 at 1e6 s 30/20 -> 20/20; spread 0.03 at 1e6 s >50/>50 -> >50/50; M2 at
                       3e7 s 50/50 -> 30/30.

b_adc/       E35b, one session (2026-12-19 10:40-13:18 UTC)
           e35_adc.jsonl             adcA 22 evaluations (seed 100, 1 s, 1,000 images, 5-bit converter and the ideal
                                     readout of the same session), the gate (layer-aware la50 as fallback, uniform
                                     u50), adcB 40 evaluations (seeds 100-104, 2,000 images, 1 s and M2 at 1e6 s)
           sessions_adc/20261219_104431/selftest.json   the self-test of the session
           analysis_adc/             python3 scripts/colab/e35/e35_analyze.py --e32 reports/e32/set_a/e32.jsonl
                                       --adc reports/e35/b_adc/e35_adc.jsonl --out reports/e35/b_adc/analysis_adc
           Results   : cost of the converter at 1 s (ideal minus 5-bit, points): layer-aware 5/10/20/30/50 %
                       29.2/15.9/9.0/6.5/5.1, uniform 66.2/60.1/37.9/13.2/4.5; no protection 74.3. Drift loss at 1e6 s
                       with the 5-bit converter: la50 -0.44 [-1.15, +0.27], u50 +0.38 [-0.43, +1.20]; with the ideal
                       readout on the same images +0.24 [-0.07, +0.55] and +0.24 [-0.22, +0.68].

c_adc/       E35c, one session (2026-12-20 01:44-04:05 UTC), on E35b's GPU type
           e35c_adc.jsonl            adcC_check 8 evaluations (E35b's seed 100 recomputed) and adcC 40 evaluations
                                     (seeds 105-109, la50 and u50, 5-bit converter and ideal readout, 1 s and M2 at
                                     1e6 s, 2,000 images)
           e35c_adc_decision.json    seed 100 against E35b: 0 images differ in all 8 cells, so seeds 105-109 are pooled
                                     with E35b's 100-104
           analysis_adcC/            python3 scripts/colab/e35/e35_analyze.py --e32 reports/e32/set_a/e32.jsonl
                                       --adc reports/e35/b_adc/e35_adc.jsonl --adc-c reports/e35/c_adc/e35c_adc.jsonl
                                       --out reports/e35/c_adc/analysis_adcC
           Results   : ten seeds. Drift loss at 1e6 s with the 5-bit converter: la50 -0.45 [-0.98, +0.09], u50 +0.39
                       [-0.16, +0.95], both within one point; with the ideal readout +0.14 [-0.11, +0.40] and +0.08
                       [-0.27, +0.44]. 5-bit minus ideal drift loss: la50 -0.59 [-1.22, +0.05], u50 +0.31 [-0.34,
                       +0.96]. Cost of the converter at 1 s: la50 3.91 [2.84, 5.00], u50 4.55 [3.35, 5.77] points.

Status   : NEW FILES.
