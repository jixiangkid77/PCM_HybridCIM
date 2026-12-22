P2R-E32/E33  Drift-model sweep and protection-budget sweep on ResNet-50 (Colab run of 2026-12-18/19)
=====================================================================================================
Run      : scripts/colab/e32/E32_Colab.ipynb on Google Colab, FP32 (TF32 off), one session (2026-12-18 15:09 to
           22:23 UTC); results were written to MyDrive/PCM_HybridCIM/E32/ and copied here.
Files    : set_a/e32.jsonl        1,227 evaluations (check 5, mu 4, need 305, prot 310, budget 560, noise 43), the
                                  metadata row with the SHA-256 of the code, and the per-seed information rows
           set_a/e22check.jsonl   the E22 cross-check of the same session (6 cells, 12 comparisons: 0 images differ)
           set_a/selftest.json    the self-test of scripts/colab/e32/e32_resnet.py --selftest (pass)
           set_a/set.json         the start time of the file set
           e32_active.json, e32_sessions.jsonl   the record of the session (its session folder stayed on Drive;
                                                 its cross-check and self-test are in set_a/)
           analysis/              output of scripts/colab/e32/e32_analyze.py (e32_summary.txt, e32_summary.json,
                                  e32_tables.csv); re-running the analysis reproduces them:
                                    cd reports/e32
                                    python3 ../../scripts/colab/e32/e32_analyze.py --e32 set_a/e32.jsonl \
                                      --e22check set_a/e22check.jsonl --e22stored ../e22/e22b_primary.jsonl \
                                      --out analysis
Notes    : the code hashes in the metadata row equal those of scripts/colab/e32/ and scripts/colab/e22/e22e/.
           The mu check found 65-84 of 5,000 predictions changed (accuracy within 0.22 points): the effective
           weights agree to 2.4e-7 of the INT8 full scale and the per-layer INT8 activation rounding turns this
           float rounding into prediction flips; the mean of the exponent cancels in the arithmetic.
Status   : NEW FILES.
