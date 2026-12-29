# PCM_HybridCIM

RTL design, scripts, simulation records and results of my study of a hybrid SRAM / phase change memory (PCM) compute-in-memory accelerator for LeNet-5.

The drift-sensitive weights chosen by a layer-aware allocation are served as exact INT8 products from an SRAM partition, and all other weights stay on a fixed PCM crossbar that is read through a 5-bit ADC. An address-map unit (AMU) tells every weight where it is stored. In the first design (E8) it reads mask-programmed ROM tables that hold the slot of every weight; in the final design (E9, E38) it reads one 40-bit ROM word per entry of 25 weights, with the assignment bit of each weight and the number of protected weights of its layer before the entry, and computes the slots from them. The SRAM partition was first built as 25 single-port banks of 128 x 8 bit, one for each of the 25 lanes (E10); in the final design it is eight banks of 400 x 8 bit with eight multipliers, which work through the protected weights of a step in up to four turns while the crossbar converts (E37, E38). Everything here is simulation and layout.

## What the study covers

1. Accuracy under conductance drift and programming noise, with a 5-bit ADC and an ideal converter, for LeNet-5 on MNIST and ResNet-50 on ImageNet: no protection, a uniform per-layer allocation and the layer-aware allocation at the same budget. A law predicts losses of up to about 10 points of ResNet-50 and DenseNet-121 from one number (`notes/e42.md`).
2. The RTL implementation of the full LeNet-5 accelerator, synthesis to the SkyWater SKY130 standard cells with Yosys, and gate-level simulation of complete inferences.
3. Post-layout simulation with ngspice of the ROM and SRAM macros generated with OpenRAM: read correctness, read margins, energy and leakage, across process corners and temperatures.
4. Area and energy of the PCM crossbar with NeuroSim (22 nm, and 130 nm for comparison).
5. Placement and routing of the protection path (address-map unit, ROM macros, SRAM banks and multipliers) as one block, with its timing at four corners.

## Layout

Every file lies in the folder of its step; each top folder has a `README.md` with its index.

| Folder | Content |
|---|---|
| `rtl/src`, `rtl/tb` | Verilog of the accelerator and its testbenches |
| `rtl/synth`, `rtl/stub` | versions of the modules prepared for synthesis; black-box declarations (memories, address decoders, crossbar, configuration registers) |
| `rtl/e8` | address-map unit, ROM macro models, PCM compute unit with the address-map unit, two-cycle SRAM pool, conv1 register cache; testbenches in `rtl/e8/tb` |
| `rtl/e9` | the AMU of the final address map (`amu9_top.v`, `amu9_core.v`, `amu9_decode.v`), the ROM model and its black box, and the compute unit with this AMU; testbenches in `rtl/e9/tb`; the md5 lists that the flows check first in `rtl/e9/manifests` |
| `rtl/e10` | the protected-weight store as 25 single-port banks (with and without clock gating), the bank model and its black box, and the compute units with it (with and without the conv1 cache); testbenches in `rtl/e10/tb`, md5 lists in `rtl/e10/manifests` |
| `rtl/e36` | the correction list and the direct map of E36 (`notes/e36.md`) |
| `rtl/e37` | the exact path on eight SRAM banks and eight multipliers in turns, for the map and for the list (`notes/e37.md`) |
| `rtl/e38` | the final exact path: the turns of E37 with the first row read before the step, every path within its cycles at the slow corner (`notes/e38.md`) |
| `rtl/e39` | the model of the crossbar with every weight at its place, for the runs with other allocations (`notes/e39.md`) |
| `rtl/e41` | the exact path for arrays of 25 to 256 rows, and the computation of all weights digitally for comparison (`notes/e41.md`) |
| `scripts` | flows and analyses, one folder per step (`scripts/README.md`); the accuracy study on Google Colab in `scripts/colab`, the figure sets in `scripts/figures` |
| `data` | inputs of the RTL simulations for the two trained models A and B: quantized weights, protected-weight indices, drift exponents, address-map tables, lookup tables, 100 MNIST test images, golden outputs; the trained models themselves in `data/source_models` |
| `reports` | logs and results, one folder per step (`reports/README.md`) |
| `figures` | the figure sets (`figures/README.md`) |
| `notes` | the steps added later, each with its method, results and commands: `e22_v84.md` (E22 and the v8.4 runs), `e32_e35.md`, `e36.md`, `e37.md`, `e38.md`, `e39.md`, `e40.md`, `e40_1.md`, `e41.md`, `e42.md`, `e42_1.md`, `e42_2.md`, `e42_3.md`, `e43.md`, `e44.md` |

The Python analysis scripts use paths relative to the repository root, or take the root as `--paper2` (use `.`). The shell flows find the root from their own place; the tools and the process design kit are set through the variables at their top. The Yosys scripts of `scripts/e1_e3` read the RTL relative to the root and the SKY130 Liberty file from `work/sky130_fd_sc_hd__tt_025C_1v80.lib` (copy or link it there); `work/` also takes their intermediate files. Logs recorded before the folders were arranged name a script as `scripts/<name>` and a log as `reports/<name>`; the file has the same name in its present folder.

## Steps and results

| Step | What | Scripts | Results |
|---|---|---|---|
| Accuracy | drift sweeps of LeNet-5 and ResNet-50 | `scripts/colab/`, `scripts/colab/lenet_pre_package/`, `scripts/accuracy/` | `reports/accuracy/` |
| Data | quantization, protection split, address-map tables, golden outputs | `scripts/data/` | `data/`, `reports/checks/source_models_check.txt` |
| 12c, 12e | synthesis of the full design; NeuroSim and OpenRAM baseline | `scripts/e1_e3/preprocess_synth_rtl.py`, `scripts/e1_e3/yosys_12c_sky130.ys`, `scripts/openram_lib/` | `reports/e1_synthesis/`, `reports/12e_neurosim/`, `reports/12e_openram/` |
| E1e, E3 | flip-flop census; synthesis with and without clock gating | `scripts/e1_e3/` | `reports/e1_synthesis/p2r_e1e_*`, `reports/e3/` |
| E4, E5 | gate-level simulation of the synthesized design; power from its switching activity with OpenSTA (earlier netlists, see the note on E3 to E5 below) | `scripts/e4_e5/` | `reports/e4_e5/` |
| E7 | NeuroSim crossbar at 130 nm | `scripts/e7/` | `reports/e7_neurosim/` |
| E8.1 to E8.3 | tool checks, macro footprints, lookup traces of one inference, ROM contents | `scripts/e8/setup/` | `reports/e8_logs/`, `reports/e8_rom/trace/` |
| E8.4a | organization, generation and read margins of the ROM macros; margin model | `scripts/e8/rom_margin/e8_4_rom_bench.py`, `scripts/e8/rom_margin/e8_4a*` | `reports/e8_rom/e8_4a*/` |
| E8.4b | ROM energy from post-layout simulation of the lookup sequences | `scripts/e8/rom_energy/e8_4b_*` | `reports/e8_rom/e8_4b*/`, `reports/e8_rom/e8_4b*.txt` |
| E8.4c, E8.4f | SRAM macro characterization | `scripts/e8/sram/e8_4c*`, `scripts/e8/sram/e8_4f_*` | `reports/e8_rom/e8_4c*/`, `reports/e8_rom/e8_4f/` |
| E8.4d | Monte Carlo of the ROM read margins | `scripts/e8/rom_margin/e8_4d_*` | `reports/e8_rom/e8_4d/` |
| E8.4e | ROM and SRAM at other corners and temperatures | `scripts/e8/rom_energy/e8_4e_*`, `scripts/e8/sram/e8_4e_sram_*` | `reports/e8_rom/e8_4b_c_*/`, `reports/e8_rom/e8_4e_*`, `reports/e8_rom/e8_4e_sram/` |
| E8.5 | AMU against the reference lookups (RTL and gate level), AMU power, two-cycle SRAM read, parked ROM macros, conv1 cache, macros at rest on an all-ones word | `scripts/e8/amu/`, `scripts/e8/rom_energy/e8_5*` | `reports/e8_rom/e8_5*/` |
| E8.5g | ROM energy with the measured parked floor | `scripts/e8/rom_energy/e8_5g_drom.py`, `scripts/e8/rom_energy/e8_5d_range.py` | `reports/e8_rom/e8_5g/`, `reports/e8_rom/e8_5d_range.*` |
| E8.6 | ROM energy per inference; energy and area of the E8 design (the final ones are those of E9.5) | `scripts/e8/rom_energy/e8_6a*`, `scripts/e8/cost/e8_6_*` | `reports/e8_rom/e8_6a*/`, `reports/e8_6/` |
| E8.7 | gate-level energy of the digital logic over one inference | `scripts/e8/cost/e8_7_*` | `reports/e8_7/` |
| E9.0 | 40-bit address-map words: the tables of both models, and two probe ROM macros of model A with 8 and with 6 words per row (generation, bit check, extraction, LVS, read margins at four conditions) | `scripts/e9/e9_0_*` | `reports/e9_rom/tables/`, `reports/e9_rom/e9_0/`, `reports/e9/logs/e9_0_rom_probe.log` |
| E9.1 | RTL of the AMU of E9: the ROM images, full inferences of both models against the reference lookups of E8.5c, synthesis | `scripts/e9/e9_1_*` | `reports/e9/e9_1/`, `reports/e9/logs/e9_1_amu_rtl.log` |
| E9.2 | the 14 ROM macros of the address map (7 per model, 48 rows x 8 words x 40 bit): generation, bit check, extraction, LVS, read margins at four conditions | `scripts/e9/e9_2_rom_macros.sh` | `reports/e9_rom/e9_2/`, `reports/e9/logs/e9_2_rom_macros.log` |
| E9.3, E9.3b, E9.3c | ROM energy from post-layout runs of real lookup sequences of every macro; a held-out check of the lookup model; the power of a macro at rest after a read | `scripts/e9/e9_3_*`, `scripts/e9/e9_3b_*`, `scripts/e9/e9_3c_*` | `reports/e9_rom/e9_3/`, `reports/e9_rom/e9_3b/`, `reports/e9_rom/e9_3c/`, `reports/e9/logs/e9_3c_rom_rest.log` |
| E9.4 | gate-level energy of the AMU of E9 over one inference | `scripts/e9/e9_4_*` | `reports/e9/e9_4/` |
| E10.0 | the protected-weight store as 25 single-port banks (slot s in bank s mod 25): conflict check of both models, unit test, full inferences, synthesis of the pool logic | `scripts/e10/e10_0_*` | `reports/e10/e10_0/`, `reports/e10/logs/e10_0_banked_sram.log` |
| E10.1 | the 128 x 8 bank macro, in two variants (as generated and checked for the route short of E8.4c, and with the precharge of the sense-amplifier inputs added): generation, extraction, LVS, read energy, read time and leakage, and both variants at six conditions | `scripts/e10/e10_1_*`, `scripts/e10/e10_1c_bank_corners.sh` | `reports/e10/e10_1f/`, `reports/e10/e10_1s/`, `reports/e10/e10_1c_f/`, `reports/e10/e10_1c_s/` |
| E10.2a, E10.2c | gate-level energy of the pool logic without and with clock gating, and of the unit without the conv1 cache | `scripts/e10/e10_2a_*`, `scripts/e10/e10_2c_*` | `reports/e10/e10_2a/`, `reports/e10/e10_2c/` |
| E10.2b | energy and area with the 25 banks and without the conv1 cache (run by E9.5) | `scripts/e10/e10_2b_recost.py` | `reports/e10/e10_2b/` |
| E9.5 | final energy and area: the address map of E9 on top of E10.2b | `scripts/e9/e9_5_recost.sh`, `scripts/e9/e9_5_recost.py` | `reports/e9/e9_5/`, `reports/e9/logs/e9_5_recost.log` |
| Figures | the figure sets | `scripts/figures/v1` to `v3`, `short`, `compact`, `core`, `e37` to `e44` | `figures/` |
| E22, v8.4 | cells stuck in the SET state; programming noise of RESET cells, recalibration and converter full scale (`notes/e22_v84.md`) | `scripts/colab/e22`, `scripts/colab/v84`, `scripts/analysis` | `reports/e22`, `reports/v84`, `reports/analysis` |
| E32 to E35 | drift models and protection budget on ResNet-50, full inference of 100 images per model on the RTL, drift with the 5-bit converter (`notes/e32_e35.md`) | `scripts/colab/e32`, `scripts/colab/e35`, `scripts/e34` | `reports/e32`, `reports/e34`, `reports/e34_verilator`, `reports/e35` |
| E36 | the address map against a list of the protected weights in the same process (`notes/e36.md`) | `scripts/e36` | `reports/e36` |
| E37 | the exact path on eight SRAM banks, map and list at 5 % and 20 % of the weights (`notes/e37.md`) | `scripts/e37` | `reports/e37` |
| E38 | the exact path within its cycles at the slow corner, placed and routed with its memory macros (`notes/e38.md`) | `scripts/e38` | `reports/e38` |
| E39 | the final design with thirteen allocations of the protected weights, from none to all; what a limit per layer costs under drift; the fewest banks for every allocation (`notes/e39.md`) | `scripts/e39`, `scripts/analysis/layer_limit.py`, `bank_rule.py` | `reports/e39`, `reports/analysis/layer_limit.txt`, `bank_rule.txt` |
| E40 | where the protected weights of ResNet-50 have to lie: single weights, channels, layers and layers with a tenth of the others, compared by weights and by reads (`notes/e40.md`) | `scripts/colab/e40`, `scripts/analysis/protected_reads.py` | `reports/e40`, `reports/analysis/protected_reads.txt` |
| E40.1 | placements chosen by a score with the sensitivity of the layers and by a price per read, and the effect of the scale of the weights (`notes/e40_1.md`) | `scripts/colab/e40_1` | `reports/e40_1` |
| E41 | the exact path for arrays of 25, 64, 128 and 256 rows: fewest banks, area, clock and energy against all weights digital, also with the placements of the drift law (`notes/e41.md`) | `scripts/e41` | `reports/e41` |
| E42 | a law that predicts the accuracy lost to drift from one number: the drift strength times the harm of the weights left in the arrays (`notes/e42.md`) | `scripts/e42` | `reports/e42` |
| E42.1 | the law on DenseNet-121, and the placements that it gives: at 10 and 20 % of the weights of ResNet-50, half of the reads at the accuracy of the layer-aware allocation (`notes/e42_1.md`) | `scripts/colab/e42_1`, `scripts/e42` | `reports/e42_1` |
| E42.2 | ten new seeds: half of the reads also at 5 % of the weights, and the placements of the law against the largest weights of the network (`notes/e42_2.md`) | `scripts/colab/e42_2` | `reports/e42_2` |
| E42.3 | the Fisher score alone in the place of the harm: the law needs both factors (`notes/e42_3.md`) | `scripts/e42` | `reports/e42` |
| E43 | the placements of the law on the accelerator (LeNet-5): function and energy on the final circuit, accuracy with converters of 5 and 6 bits, also with noise and offset (`notes/e43.md`) | `scripts/e43` | `reports/e43` |
| E44 | the drift law and two placements on ResNet-50 behind converters of 5 and 6 bits (`notes/e44.md`) | `scripts/colab/e44` | `reports/e44` |

The flow logs of E8 are in `reports/e8_logs/`.

Other helpers: `scripts/data/smoke_test_real_data.py` (a real-data check of one MAC slice), `scripts/data/report_addr_rom_capacity.py` (writes `reports/checks/addr_rom_capacity_report.txt`), `scripts/e4_e5/make_sta_readable.sh` (netlists in the form OpenSTA reads) and `scripts/e4_e5/watch_e4.sh` (progress of E4). The logs `reports/checks/step9_*`, `reports/checks/step10b_*`, `reports/checks/p2r_e0_flop_power.log` and `reports/checks/rtl_files.txt` are records of earlier checks.

## Recomputing the main numbers

From the repository root, with Python 3 and the packages in `requirements.txt`:

```bash
# accuracy tables from the saved results
python3 scripts/accuracy/accuracy_tables.py

# ROM energy per inference from the ROM runs at relative tolerance 1e-5, and the judgment of these runs against those at 1e-4
python3 scripts/e8/rom_energy/e8_6a3_rom_energy.py --paper2 . --model-json reports/e8_rom/e8_4b_rel5/model.json --out reports/e8_rom/e8_6a3_rel5/d_rom.json
python3 scripts/e8/rom_energy/e8_4b_rel5_judge.py reports/e8_logs/e8_4b_rom_energy_rel5.log reports/e8_logs/e8_6a3_rom_energy_rel5.log reports/e8_rom/e8_4b_rel5/model.json reports/e8_rom/e8_6a3_rel5/d_rom.json reports/e8_rom/e8_4b_rel4/model.json reports/e8_rom/e8_6a3_rel4/d_rom.json > reports/e8_rom/e8_4b_rel5_judge.txt

# ROM energy at other corners, the parked-floor correction, and the final energy and area
python3 scripts/e8/rom_energy/e8_4e_compare.py --ref reports/e8_rom/e8_4b_rel5/model.json --split reports/e8_rom/e8_4e_split.json --out reports/e8_rom/e8_4e_compare.json ttm40=reports/e8_rom/e8_4b_c_ttm40/model.json tt85=reports/e8_rom/e8_4b_c_tt85/model.json ff25=reports/e8_rom/e8_4b_c_ff25/model.json ss25=reports/e8_rom/e8_4b_c_ss25/model.json ff85=reports/e8_rom/e8_4b_c_ff85/model.json
python3 scripts/e8/rom_energy/e8_4e_rule_c.py reports/e8_rom/e8_4e_compare.json reports/e8_rom/e8_4e_split.json reports/e8_rom/e8_5d_park/d_rom_e85d.json reports/e8_rom/e8_4e_rule_c.json
python3 scripts/e8/rom_energy/e8_5d_range.py reports/e8_rom/e8_6a3_rel5/d_rom.json reports/e8_rom/e8_5d_park/d_rom_e85d.json reports/e8_rom/e8_4e_split.json reports/e8_rom/e8_5d_range.json
python3 scripts/e8/rom_energy/e8_5g_drom.py --paper2 . --e84e-compare reports/e8_rom/e8_4e_compare.json --e84e-split reports/e8_rom/e8_4e_split.json --rule-c reports/e8_rom/e8_4e_rule_c.json --out reports/e8_rom/e8_5g/e8_5g_drom.json
python3 scripts/e8/cost/e8_6_summary.py

# final energy and area: E10.2b (25 SRAM banks, no conv1 cache) and E9.5 (the address map of E9), with their checks
bash scripts/e9/e9_5_recost.sh

# area, energy and timing of the final protection path and of its alternatives (E36 to E38), with other allocations (E39), and for wider arrays (E41)
python3 scripts/e37/e37_summary.py
python3 scripts/e38/e38_summary.py
python3 scripts/e39/e39_summary.py
python3 scripts/e41/e41_summary.py

# what a limit of a tenth per layer costs under drift
python3 scripts/analysis/layer_limit.py

# where the protected weights have to lie, by weights and by reads
python3 scripts/analysis/protected_reads.py --e40 reports/e40/e40_place.jsonl --stat reports/e40/e40_stat.json
python3 scripts/colab/e40_1/e40_1_analyze.py --e401 reports/e40_1/e40_1_reads.jsonl --e40 reports/e40/e40_place.jsonl --stat401 reports/e40_1/e40_1_stat.json --stat40 reports/e40/e40_stat.json --out reports/e40_1/analysis
python3 scripts/colab/e42_1/e42_1_analyze.py --resnet reports/e42_1/e42_1_resnet.jsonl --densenet reports/e42_1/e42_1_densenet.jsonl --e40 reports/e40/e40_place.jsonl --out reports/e42_1/analysis
python3 scripts/colab/e42_2/e42_2_analyze.py --resnet reports/e42_2/e42_2_resnet.jsonl --densenet reports/e42_2/e42_2_densenet.jsonl --e421-resnet reports/e42_1/e42_1_resnet.jsonl --e421-densenet reports/e42_1/e42_1_densenet.jsonl --e40 reports/e40/e40_place.jsonl --out reports/e42_2/analysis
python3 scripts/e43/e43_summary.py
python3 scripts/e43/e43_1_steps.py summary
python3 scripts/e43/e43_2_noise.py summary
python3 scripts/e43/e43_3_reads.py summary
python3 scripts/colab/e44/e44_analyze.py --e44 reports/e44/e44_resnet.jsonl --adc reports/e35/b_adc/e35_adc.jsonl --out reports/e44/analysis

# the drift law (E42) from its result files, and how its constant depends on the weights of the fit
python3 scripts/e42/e42_law.py
python3 scripts/e42/e42_fit_weights.py

# the fewest SRAM banks that serve every allocation in the conversion time
python3 scripts/analysis/bank_rule.py

# figures 1 to 14
bash scripts/figures/v1/make_figures.sh > figures/v1/figure_scripts_output.txt

# figures 1 to 7 of the short set
bash scripts/figures/short/make_figures_short.sh > figures/short/figure_scripts_output.txt
```

These commands overwrite the stored files in `reports/` and `figures/` with the same numbers, and the text outputs stored next to them (`*.txt`, `*.log`) are the printed output of the same commands. The E8.6a-3 command prints its log to the screen; the stored `reports/e8_logs/e8_6a3_rom_energy_rel5.log` is that of the run on my machine, with its date, run time and absolute paths. With `reports/e8_rom/e8_4b_rel4/model.json` and `--out reports/e8_rom/e8_6a3_rel4/d_rom.json` the same command gives the stored file of the runs at 1e-4 up to the last digit of a few numbers. The figures were made with matplotlib 3.10.9, cairosvg 2.9.1 (cairo 1.18.0) and the Liberation Sans font; with these a rerun gives the same PNG files, and PDF files that differ only in their creation date. Another font gives slightly different images. The figures of the short set were made with matplotlib 3.11.2 and the Liberation Sans font, at their printed size: one column 3.5 in wide, the page width 7.16 in.

## Checks of single numbers

Each command writes the file that is stored in the repository:

```bash
# the trained models and protection ratios of data/source_models against data/rtl_inputs_A and data/rtl_inputs_B (reads the .pth files without PyTorch; the activation scales are taken from the scales.txt files)
python3 scripts/data/check_source_models.py > reports/checks/source_models_check.txt

# numerical settings: the ROM runs at relative tolerances 1e-3, 1e-4 and 1e-5; the SRAM time step on a smaller macro
python3 scripts/e8/rom_energy/e8_4b_reltol_check.py > reports/e8_rom/e8_4b_reltol_check.txt
python3 scripts/e8/sram/e8_4c_tstep_compare.py > reports/e8_rom/e8_4c_tstep/tstep_compare.txt

# SRAM: analytical figures of the OpenRAM timing libraries of the macro, per read and per inference; what a gate-level power analysis (OpenSTA) charges from the library;
# the read failure before the precharge of the sense-amplifier inputs
python3 scripts/openram_lib/sram_lib_energy.py > reports/12e_openram/lib_20260608/sram_lib_energy.txt
sta -no_init -no_splash -exit scripts/openram_lib/sram_lib_opensta.tcl > reports/12e_openram/lib_20260608/sram_lib_opensta.log
python3 scripts/e8/sram/e8_4c_diag_summary.py > reports/e8_rom/e8_4c_resume2_diag/diag_summary.txt

# ROM read margins: the synthetic table; Shapiro-Wilk p of the Monte Carlo samples (needs scipy)
python3 scripts/e8/rom_margin/e8_4a9_synthetic_report.py --paper2 . > reports/e8_rom/e8_4a9/synthetic_report.txt
python3 scripts/e8/rom_margin/e8_4d_shapiro.py > reports/e8_rom/e8_4d/e8_4d_shapiro.txt

# AMU energy by block and the clock-gating cells (model A); four constants of scripts/e8/cost/e8_6_summary.py
python3 scripts/e8/cost/e8_7_amu_blocks.py > reports/e8_7/A/power/amu_blocks.txt
python3 scripts/e8/cost/e8_6_constants.py > reports/e8_6/e8_6_constants.txt

# ROM energy of E9 from the stored runs (E9.3 ends with NOT ALL PASS: its check window of macro A k1 misses gate V3, the reason for E9.3b); the last line of each text gives the output path
python3 scripts/e9/e9_3_tools.py judge --plan reports/e9_rom/e9_3/plan.json --runs reports/e9_rom/e9_3/runs --e91 reports/e9/e9_1/rtl --bins reports/e9_rom/e9_2/bins --out reports/e9_rom/e9_3/e9_3_summary.json > reports/e9_rom/e9_3/e9_3_summary.txt
python3 scripts/e9/e9_3b_tools.py judge --plan3 reports/e9_rom/e9_3/plan.json --runs3 reports/e9_rom/e9_3/runs --plan reports/e9_rom/e9_3b/plan.json --runs reports/e9_rom/e9_3b/runs --e91 reports/e9/e9_1/rtl --bins reports/e9_rom/e9_2/bins --out reports/e9_rom/e9_3b/e9_3b_summary.json > reports/e9_rom/e9_3b/e9_3b_summary.txt
```

The LeNet-5 accuracy with the 5-bit ADC (`reports/accuracy/lenet_imc_full_pre.json`) comes from a GPU run on Colab. It needs PyTorch and torchvision, downloads MNIST into `./_mnist` and keeps its progress in `./lenet_pre_ckpt.json`; from the repository root:

```bash
python3 scripts/colab/lenet_pre_package/run_lenet_gpu_pre.py --src-dir data/rtl_inputs_A --v3-dir data/rtl_inputs_A_v3 --mnist --out reports/accuracy/lenet_imc_full_pre.json
```

The simulation flows use Icarus Verilog, Yosys, OpenSTA, OpenROAD (power analysis of E8.7, E9.4, E10.2a and E10.2c), ngspice, OpenRAM, Magic, Netgen and NeuroSim, with the SkyWater SKY130 PDK.

## Notes on some numbers

- Protected weights. `data/rtl_inputs_A/protection_summary.txt` (3,071) and `data/rtl_inputs_B/protection_summary.txt` (3,072) are from an earlier export that rounded the count of each layer down, and `rtl/src/weight_memory.v`, which holds every weight in per-layer arrays with a protection bitmap read from `protected_*.hex` files, is an earlier module that the accelerator no longer instantiates. Everything else uses the split of `scripts/data/03_split_protected.py`, which rounds to the nearest count and protects 3,074 weights in both models (`data/rtl_inputs_A/split_summary.json`, `data/rtl_inputs_A_v3/split_summary_v3.json`, and the same for B).
- SRAM analytical figures. The timing library in `reports/12e_openram/lib_20260608/` comes from a run of OpenRAM 1.2.49 that writes only the netlist (`netlist_only = True`) with the configuration of the simulated macro, which sets a single output load of 6.89 fF (`use_specified_load_slew = [(6.89, 0.005)]`; the compiler warns that this option makes the load and slew data of the library inaccurate); `netlist_only_regeneration/` next to it holds a rerun that gives the same library byte for byte, with the compiler's log. Every `internal_power` entry of its clock pin is 11.81819, for reads, writes and a deselected port alike, and its leakage is 34.375 µW. In the units of the library an entry is an energy per clock transition, so a gate-level power analysis charges 23.64 pJ for a read, one rising and one falling transition, and the same for a write or a deselected cycle (`scripts/openram_lib/sram_lib_opensta.tcl`). OpenRAM's analytical model computes the number as the dynamic power of the macro in mW: every gate switches with a fixed transition probability at the 100-MHz default event frequency of the technology and drives the last output load of the library, and each column of the bit-cell array is charged the drain capacitance of its 257 access transistors switching through half the supply; read as a power at 100 MHz, the number is 118.2 pJ per cycle. Of the 11.818 mW, 6.53 mW come from the 258 word-line drivers (those of the 257 rows and of the replica bit line), 3.76 mW from the bit lines and 1.53 mW from the other gates (`netlist_only_regeneration/power_breakdown.txt`, from `scripts/openram_lib/openram_power_breakdown.py` run in the OpenRAM installation). With the compiler's default loads (1.7225, 6.89 and 27.56 fF) the model takes 27.56 fF and gives 14.7287 mW, 29.46 pJ per read (`reports/12e_openram/lib_default_loads/`, the same generation without `use_specified_load_slew`). The leakage is a placeholder of 1 nW per bit cell and per gate. The libraries written with the layout of the simulated macro (`reports/e8_rom/e8_4c/`, `reports/e8_rom/e8_4f/`, the same configuration with `netlist_only = False`) and the one written with the macro on 2026-05-13 with the default loads (`reports/12e_openram/macros/paper2_sram_pool_8x4096/`) have the same leakage and about 1.6e11 in the same entries, because the compiler scales the bit-line wire capacitance by 1e12 (`reports/12e_openram/wire_scale_check/`); with the configuration reported in OpenRAM issue #294 the compiler writes with the layout exactly the 1.034875e+10 reported there, and 2.40 mW without the factor (`reports/12e_openram/wire_scale_check/issue294/`). These libraries give a minimum clock period of 1.339 to 1.769 ns and the data at most 0.478 ns after the falling clock edge. The ROM compiler of the same version writes no timing library (`rom_compiler.py` writes the netlist and the Verilog model, and with the layout LEF and GDS). `scripts/openram_lib/sram_lib_energy.py` prints these libraries, the energy per read in both readings and with both load settings, the wire term, and the energy per inference priced with the library. The earlier SRAM characterization script `scripts/e8/sram/e8_4c_sram_char.sh` and its logs (`reports/e8_logs/e8_4c_sram_char_resume2.log`, `reports/e8_logs/e8_4c_sram_char_resume3.log`, `reports/e8_logs/e8_4f_sram_char.log`) call the entry "11.81819 pJ per access"; it is the energy of one clock transition, and a read takes two.
- ROM coverage level. The 0.045 V for the columns farther away (`FAR` in `scripts/e8/rom_margin/e8_4a11_select.py`) is measured on the synthetic table of E8.4a-9: the same designed cell (Z 0, T 11, L 36, row 47) with the same two adjacent columns (joined_all) reads 1.017 V in macro k0 and 0.972 V in macro k2 (`reports/e8_rom/e8_4a9/synthetic_report.txt`); its column and the two adjacent columns hold the same bits in both macros, which differ in the columns farther away (the design in `scripts/e8/rom_margin/e8_4a9_make_synthetic.py`).
- Netlists of E3 to E5. `scripts/e1_e3/preprocess_synth_rtl.py` strips `$readmemh` from the copies in `rtl/synth`, so `rtl/synth/layer_desc_rom.v`, which E3 synthesizes, keeps its default right shift of 8 in every layer, whereas the RTL with the real data reads 9, 9, 8, 8, 8 for model A and 10, 10, 10, 9, 9 for model B (`data/rtl_inputs_A_v3/rshift_per_layer.hex`, `data/rtl_inputs_B_v3/rshift_per_layer.hex`). The gate-level test of E4 compares only the class, so this was not noticed there, and the E4 waveforms and the E5 power come from netlists with these shifts. They are kept as records. The final logic area and energy and the gate-level check are those of E8.7, which synthesizes each model with its real shifts (check S0 in `reports/e8_7/e8_7_summary.txt`) and compares the RTL and gate-level runs with the golden outputs of every layer (check F1).
- Address-map ROM of E9 (`reports/e9/e9_5/e9_5_summary.txt`). The lookups are priced with a lookup model fitted on the 616 lookups of E9.3 and E9.3b (row position, zero bits of the row and of the word), the lookup-and-park pairs of the convolution layers with a fit per model, and the time at rest with the power measured in E9.3c up to 1 ms after a read. As in E8, the modelled parts are divided by one plus the mean error of the runs left out in turn (macros for the lookups, pairs for the pairs), and the range spans two standard errors on each side. The pin capacitances that E9.3c reports come from the source currents in the waveforms of its runs, which are not stored, so its judgment leaves them empty without these files.
- Constants of `scripts/e8/cost/e8_6_summary.py`. The crossbar energy of 0.263 µJ, the crossbar areas of 2.27 and 0.68 mm² and the activation buffer of 0.669 mm² are recomputed from the NeuroSim and OpenRAM outputs in this repository by `scripts/e8/cost/e8_6_constants.py`.

## What is not here

- SPICE netlists, extracted layouts and GDS files of the memory macros, and the waveform dumps and simulator logs of the post-layout, RTL and gate-level runs (tens of GB). The scripts regenerate them; the per-run `result.json` and `tb_meta.json` files and the summaries are included.
- The flow logs of E9.3, E9.3b, E9.4, E10.1, E10.2a and E10.2c; the gates and results of these steps are in their summaries (`e9_3_summary.txt`, `e9_3b_summary.txt`, `e9_4_summary.txt`, `e10_1_summary.json`, `e10_1c_summary.json`, `e10_2a_summary.txt`, `e10_2c_summary.txt`).
- Gate-level netlists of the full accelerator (about 20 MB each); the Yosys scripts regenerate them. For model A, `reports/e8_7/A/names.tsv.gz` keeps the original name of every cell of the netlist analyzed in E8.7.
- The MNIST and ImageNet datasets (`data/` holds only the 100 MNIST test images used by the testbenches), and the tools and the process design kit.

## License

MIT for my code and data (see `LICENSE`). Files that come from, or were generated with, third-party software or data keep their own terms (see `THIRD_PARTY_NOTICES.md`).
