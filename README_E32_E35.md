# E32 to E35: drift models and protection budget on ResNet-50, full inference on the RTL, and the 5-bit converter

This file describes what I added on top of `README.md` and `README_E22_v84.md`: the drift-model and protection-budget sweeps on ResNet-50 (E32 and E33), the full LeNet-5 inference of 100 MNIST test images per model on the RTL of E9 (E34), and ten seeds for the knife-edge budget decisions together with drift under the 5-bit converter of the accelerator (E35). In the notebooks and the code, P2 means the accelerator and the accuracy study of this repository, and P1 the layer-aware selective protection of Ji and Namba (IEEE Access, 2026).

## E32 and E33: which part of the drift model sets the need for protection, and the budget it needs

The defect-free array of E22 (ResNet-50, the same 5,000 ImageNet validation images, the ideal converter, E22's seeds 100 to 104 and draws) under drift models that differ in three ways, and under the layer-aware allocation of P1 at smaller budgets.

- Drift models: the exponent nu ~ N(mu, sd) with sd in {0.004, 0.008, 0.012, 0.016, 0.02, 0.03, 0.045}, drawn per weight (P2's (4)) or per cell, with the open-loop compensation t^mu or the closed loop of E22 (one gain per layer from the summed column current); and IBM's state-dependent exponent (Rasch et al. 2023) with the digit 3 at 50 % and 25 % of Gmax. The mean mu cancels under both compensations; the plan keeps mu = 0.049 and checks this on four evaluations.
- Programming noise on the programmed cells (R0 of P2's Section VI-F), and without programming noise.
- Allocations: none; P1's layer-aware allocation on P1's measured per-layer drift sensitivity of ResNet-50 (`data/p1_resnet50/Data_StepB1_LayerSensitivity_AGG.csv`); and the uniform allocation, the same share in every layer. Within a layer the weights of largest |w| are protected.
- Parts: E32a (need), the unprotected array under 30 drift models at 10^6 s and 3 x 10^7 s; E32c (prot), layer-aware and uniform 50 % under the same 30 models at 10^6 s; E33 (budget), layer-aware and uniform 5, 10, 20 and 30 % under 10 drift models at 10^6 s, and 5, 10, 20 and 50 % at 3 x 10^7 s under three closed-loop per-cell models; E32b (noise), four drift models without programming noise.
- One session, 1,227 evaluations. The session first recomputed six cells of E22 with E22's own driver: E32 equals them and the stored E22 cells image for image (12 comparisons, 0 images differ).

## E34: full LeNet-5 inference of 100 MNIST test images per model on the RTL of E9

- Design: the E9.1 unit (`rtl/e9/pcm_imc_unit_e9.v` with the address map of E9 and the 25-bank pool), the crossbar in its exact (drift-free) mode, normal mode, models A and B, MNIST test images 1 to 100. The testbench `rtl/e9/tb/tb_e34_full_inference.v` is the full-inference testbench of the accelerator with the image and the golden folder set at compile time; the goldens of every layer come from `scripts/gen_full_golden_v3.py` (unchanged) through `scripts/e34_tools.py`.
- Verilator (two-state): all 200 runs with `scripts/e34v_rtl_100.sh`, each run three times with the variables without a reset at 0, at all ones and at random values, and with the values that the RTL assigns as X set by the seed of the run.
- Icarus Verilog (four-state, the simulator of E9.1): 38 of the 200 runs with the frozen runner `scripts/e34_rtl_100.sh` (A 1 to 35, B 1 to 3), and four images chosen for the data-dependent paths with `scripts/e34v_icarus.sh` (A 9, A 93, B 26 and B 49). `scripts/e34_cross.py` compares the two simulators; `scripts/e34_saturation.py` recomputes the layers and counts the saturated outputs.
- `rtl/e9/e34_manifest.md5` holds the md5 of the 15 files of the frozen runner (scripts, RTL and address-map ROMs), `rtl/e9/e34v_inputs.md5` that of the 890 compiled, data and E9.1 reference files of the Verilator run. Every gate passes; `reports/e34_record.txt` lists the gates, the results and the limits of the runs.

## E35: ten seeds for the knife-edge decisions of E33, and drift with the 5-bit converter

- E35a: seeds 105 to 109 of the cells next to each knife-edge decision of E33, and the 30 % rungs that complete the 3 x 10^7 s ladders of E33. Version 2 recomputes seeds 100 to 104 of every extended cell in its own session (the bridge), so the ten seeds of a cell come from one environment; the same seeds against E32's stored cells give the effect of the environment on the drift loss.
- E35b: the 5-bit converter of the accelerator. adcA measures the cost of the converter at 1 s for every budget (seed 100, 1,000 images); a gate chooses one layer-aware and one uniform budget; adcB gives the drift loss with the converter at 1 s and under M2 at 10^6 s (seeds 100 to 104, 2,000 images), with the ideal readout of the same images.
- E35c: seeds 105 to 109 of adcB for the two budgets of the gate. It first recomputes E35b's seed 100 (0 images differ in all eight cells), so its seeds are pooled with E35b's.
- `reports/e35/README.txt` gives the checks, the decisions and the main results of the three runs.

The decision rules of E32 to E35 were fixed before the runs; the notebooks and the analysis scripts state them.

## Layout

| Folder | Content |
|---|---|
| `scripts/colab/e32` | `E32_Colab.ipynb` and the code files it writes and runs (`e32_core.py`, `e32_plan.py`, `e32_resnet.py`, `e32_analyze.py`); E22's code files are those of `scripts/colab/e22/e22e` |
| `reports/e32` | the record of E32 and E33 (`set_a/e32.jsonl`), the E22 cross-check of the session (`set_a/e22check.jsonl`), the self-test, the record of the session, and `analysis/` (`e32_summary.txt`, `e32_summary.json`, `e32_tables.csv`); `README.txt` describes the files |
| `data/p1_resnet50` | P1's per-layer drift sensitivity of ResNet-50 (mean Top-1 drop over 10 trials), which sets the layer-aware allocation |
| `rtl/e9/tb`, `rtl/e9` | the E34 testbench `tb_e34_full_inference.v`, and the two md5 lists of E34 |
| `scripts` | the E34 runners and tools: `e34_rtl_100.sh` and `e34_tools.py` (Icarus Verilog), `e34v_rtl_100.sh`, `e34v_icarus.sh` and `e34v_tools.py` (Verilator, and the Icarus check of four images), `e34_cross.py`, `e34_saturation.py` |
| `reports/e34_verilator` | the Verilator run: summaries and checks (`e34v_summary.txt`, `e34v_checks.json`, `e34_runs.json`, `e34_summary.txt`), the sessions (`e34v_env.txt`), the SHA-256 of the goldens, the Icarus check of four images (`e34v_icarus.txt`, `.json`, `icarus/`), and the build and simulation logs of every run (`rtl/`) |
| `reports/e34` | the Icarus runs of the frozen runner (`rtl/`), the comparison of the two simulators (`e34_cross.txt`, `.json`) and the data-dependent paths (`e34_saturation.txt`, `.json`) |
| `reports` | `e34_record.txt`, the record of E34, and the logs of the three runners (`e34v_rtl_100.log`, `e34v_icarus.log`, `e34_rtl_100.log`) |
| `scripts/colab/e35` | the notebooks `E35a_seeds_Colab.ipynb` (version 2), `E35b_adc_Colab.ipynb` and `E35c_adc_Colab.ipynb`, and the code files `e35_plan.py`, `e35_resnet.py` and `e35_analyze.py` |
| `reports/e35` | the records of E35a (`a_seeds_v2/`), E35b (`b_adc/`) and E35c (`c_adc/`), each with its session files and its analysis; `README.txt` describes the files |

## The notebooks

The E32 and E35 notebooks ran on Google Colab, each run in one session. Every notebook writes its own code files with `%%writefile`, lists their SHA-256 at the top and checks them before it starts; the code of E22 and E32 that E35 uses is written in the same way. The results stay in the folder `PCM_HybridCIM` of my Google Drive (`E32` and `E35`), and each notebook resumes after a disconnect from what is stored there. The ImageNet validation images come from the Kaggle copy of E22, with the `kaggle.json` of my account in the Drive folder of the accuracy study, and the 5,000 images are the subset of E22. The notebooks here are stored without outputs.

The code files in `scripts/colab/e32` and `scripts/colab/e35` are the latest versions, and each notebook writes the versions of its session. `E35c_adc_Colab.ipynb` writes exactly these files except `e32_analyze.py`; `E35a_seeds_Colab.ipynb` writes `e35_plan.py` and `e35_analyze.py` without the parts added for E35c, and `E35b_adc_Colab.ipynb` an earlier version, without the parts added for version 2 of E35a and for E35c. The `e32_analyze.py` that every notebook writes differs from the file here only in the first line of the summary. The metadata row of every E32 and E35 record holds the SHA-256 of the code that produced it.

## Recomputing

From the repository root, with the packages in `requirements.txt` (the analyses import PyTorch through the common modules, although they use no PyTorch function):

```bash
# E32 and E33 (the E22 cross-check reads the stored E22 cells)
cd reports/e32
python3 ../../scripts/colab/e32/e32_analyze.py --e32 set_a/e32.jsonl --e22check set_a/e22check.jsonl --e22stored ../e22/e22b_primary.jsonl --out analysis
cd ../..

# E35a, E35b and E35c
python3 scripts/colab/e35/e35_analyze.py --e32 reports/e32/set_a/e32.jsonl --seeds reports/e35/a_seeds_v2/e35_seeds_v2.jsonl --out reports/e35/a_seeds_v2/analysis_seeds_v2
python3 scripts/colab/e35/e35_analyze.py --e32 reports/e32/set_a/e32.jsonl --adc reports/e35/b_adc/e35_adc.jsonl --out reports/e35/b_adc/analysis_adc
python3 scripts/colab/e35/e35_analyze.py --e32 reports/e32/set_a/e32.jsonl --adc reports/e35/b_adc/e35_adc.jsonl --adc-c reports/e35/c_adc/e35c_adc.jsonl --out reports/e35/c_adc/analysis_adcC
```

All four give the stored files byte for byte. E34 needs Verilator and Icarus Verilog; section 7 of `reports/e34_record.txt` gives the commands, with the work folders next to the repository.

## Notes

- Intervals. Every interval of E32 to E35 is the union of a seed-paired t interval and a two-level bootstrap (seeds, and one image resample shared by all cells of a replicate), as in P2's Section VI. A budget is within one point when its decision interval of the drift loss lies inside (-1, +1) (interval rule), or when its mean drift loss is at most one point (mean rule).
- E35a and E32. The check cells of E35a differ from E32's stored cells in 50, 34 and 54 of 5,000 images (accuracy within 0.16 point), while seed 100 and the other seeds of the same cell differ in 74 to 630 images: the draws are the same and the software environment of the runtime rounds differently. This is why version 2 takes all ten seeds of a cell from its own session.
- Records and logs. The records and logs here leave out the machine, the GPU and the versions of the software, which the scripts also write, and give paths relative to the repository; no analysis reads these fields.
- E34. 100 images per model are a sample, not a proof of equivalence for all inputs; `reports/e34_record.txt` lists what the runs do not exercise.
