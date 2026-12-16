# E22 and v8.4 runs, further analyses, and the second figure set

This file describes what I added on top of `README.md`: two groups of accuracy experiments run on Google Colab after the hardware steps (E22 and the v8.4 runs), the analyses of their records, of the E9 address map and of the LeNet-5 protection allocation, and a second set of figures (`figures/v2`). In the notebooks and the code, P2 means the accelerator and the accuracy study of this repository.

## E22: cells stuck in the SET state under drift compensation

Each cell of the PCM arrays is defective with probability 1e-3, and a tenth (s = 0.1) or a half (s = 0.5) of the defects are stuck in the SET state, the rest in the RESET state. A stuck-SET cell holds the full SET conductance of 3 level spacings with a lognormal spread of 5 % and drifts with an exponent nu_x drawn per cell from N(0.005, 0.002), or N(0.028, 0.002) in the conditions whose names contain an x. Two drift models are used: M1, the drift model of the accuracy study with its open-loop compensation t^0.10, and M2, programmed cells with exponents from N(0.049, 0.008) and a closed-loop compensation that measures the gain of each layer. A weight re-encoded around a stuck cell at programming accumulates a residual once the compensation scales the analog sum.

- Networks: ResNet-50 on 5,000 ImageNet validation images with the ideal converter, seeds 100 to 104; LeNet-5 Model A with its 5-bit converter on the 10,000 MNIST test images, seeds 100 to 109.
- Settings: RA, no protection and no programming noise; RB, the layer-aware allocation at 50 % with the programming noise of the accuracy study; LeNet-5 Model A with the allocation and programming noise of the accuracy study.
- Conditions: L1 (M1, s = 0.1), L2 (M2, s = 0.1), L3 (M2, s = 0.5); RA1 and RA2 (M2, s = 0.1 and 0.5); RB1 (M1, s = 0.1), RB2 and RB3 (M2, s = 0.1 and 0.5).
- Arms (the suffix :x means an exact defect record): nofault (no defects), none (no repair), reenc:x (re-encoding), reda_w:x (drift-aware re-encoding), pair_r:x (SET pairing with a full-SET partner in the array of the other sign); the records hold further arms of the run plan (described in `e22_core.py`).
- E22a (LeNet-5) and E22b (ResNet-50): the primary conditions. In E22b the 28 layers whose weights are all protected are not read. Of the sensitivity part only LeNet-5 ran, and only in part: `e22a_sens.jsonl` holds 38 evaluations of its first condition, and the analysis reports it as incomplete. The ResNet-50 sensitivity part and E22c (ResNet-50 with the 5-bit converter), planned in `E22_Colab.ipynb`, have no records.
- E22d: RA1, RA2, RB2 and RB3 again with nu_x from N(0.028, 0.002) (RA1x, RA2x, RB2x, RB3x).
- E22e: the RB conditions with every layer read, including the 28 fully protected layers (RB1e, RB2e, RB2xe, RB3e, RB3xe); the E22e runs also recompute the original cells on the same GPU type and software (Tesla T4, torch 2.14.1), and these reproduce the stored E22b and E22d evaluations. Its notebooks call it Run 3. The first notebook stopped when the run script refused to write a second part of the original cells into the same file; the second (`E22e_Colab_v2.ipynb`, same code files) writes the two parts to two files and recomputes five cells in every session before it continues.

## v8.4 runs: programming noise of RESET cells, recalibration and converter full scale

ResNet-50 (2,000 ImageNet validation images; 10,000 for the comparisons of the uniform and layer-aware allocations with the ideal converter) and LeNet-5 Model A (10,000 MNIST test images, five seeds).

- Noise models: N0, the write-noise model of the accuracy study (noise on every cell of an unprotected nonzero weight, including its digits of zero); Nh, 0.55 sigma_p on the digits of zero only; N1, no noise on any RESET cell; Rh, 0.55 sigma_p on every RESET cell, symmetric (a bound); Rhc, the same with every conductance clipped at zero; Rhp, Rhc without the empty digit planes and without arrays for the fully protected layers; N1x2, N1x4, N1x8, N1 with 2, 4 and 8 sigma_p, and Rh2, Rhc with 2 sigma_p (ResNet-50 only).
- Readouts: the ideal converter; the 5-bit converter with its fixed full scale; the 5-bit or 4-bit converter with a full scale calibrated after programming on 512 held-out images (ImageNet validation images for ResNet-50, MNIST training images for LeNet-5), per layer and digit or per layer, digit and input bit.
- Groups of evaluations: E31 (noise models; E31L on 10,000 images), E29 (whole input or output channels in place of individual weights), E14 (AdaBS, the batch-normalization statistics recomputed after drift on the 512 held-out images), E30 (calibrated full scale), E30r (LeNet-5: E30 with a residual conductance of 0.03 level spacings on every RESET cell), A0 (anchors against the results of the accuracy study), A0g (the 5-bit anchor of Run 2 on its GPU type), CLEAN (a noise-free check), EQ (the 5-bit readout of these runs against that of the accuracy study, image for image), and B1, B2 and B4 to B12 (the cells of Run 2; B11, a conditional cell, did not run).
- Seeds: ResNet-50 0 to 9 for the noise models N0, Nh, N1, Rh, Rhc and Rhp with the ideal converter (E31, E31L; A0 holds seeds 0 to 2 of N0), 0 to 2 for everything else; LeNet-5 0 to 4.
- Run 1 holds 728 ResNet-50 and 1,423 LeNet-5 evaluations and 40 LeNet-5 calibration records, Run 2 71 ResNet-50 evaluations and 15 calibration records.

The decision rules of E22 and of the v8.4 runs were fixed before the runs in protocols that are not part of this repository; the notebooks and the code refer to their sections, and the v8.4 records carry the SHA-256 of their protocol.

## Layout

| Folder | Content |
|---|---|
| `scripts/colab/e22` | the notebooks of E22, E22d and E22e (`E22_Colab.ipynb`, `E22d_Colab.ipynb`, `E22e_Colab.ipynb`, `E22e_Colab_v2.ipynb`), and in `e22/`, `e22d/` and `e22e/` the code files that each notebook writes and runs |
| `scripts/colab/v84` | the notebooks of Run 1 and Run 2 (`P2v84_run1_Colab.ipynb`, `P2v84_run2_Colab.ipynb`), and in `v84/` the code files they write and run |
| `reports/e22` | the records of E22 (`e22_anchor.jsonl`, `e22a_primary.jsonl`, `e22a_sens.jsonl`, `e22b_primary.jsonl`), the anchor check against the accuracy study, the fingerprints of the ImageNet validation copy, and `e22_summary.txt` / `.json`; E22d and E22e in `e22d/` and `e22e/`, with their summaries, the session log of E22e and its comparison of the read and not-read versions (`e22e_compare.txt`) |
| `reports/v84` | the records of Run 1 (`v84_r50_run1.jsonl`, `v84_lenet.jsonl`) and Run 2 (`v84_r50_run2.jsonl`), and `v84_summary.txt` / `.json` |
| `scripts/analysis` | `e22_values.py` and `v84_values.py` (the accuracies, paired differences and intervals of the two groups of runs), `map_two_level.py` (a two-level encoding of the E9 address map), `channel_capacity.py` (whole input channels of LeNet-5), and `make_values.sh` |
| `reports/analysis` | the output of these four scripts: a JSON file and the printout of each |
| `scripts/figures_v2`, `figures/v2` | the second figure set: figures 1 to 4 and 9 to 12 (PNG at 600 dpi for figures 1 and 9 to 12, 300 dpi for figures 2 to 4, and PDF) with `make_figures_v2.sh` and `figure_scripts_output.txt`; figures 5 to 8 of this set are `figures/fig05_studies`, `fig06_accuracy`, `fig07_latency` and `fig08_rom_race` |

## The notebooks

The notebooks ran on Google Colab: E22d and E22e on a Tesla T4, Run 1 on an NVIDIA L4 and Run 2 on an A100, as their records state; E22a and E22b ran in the sessions of `E22_Colab.ipynb`, whose stored output shows a Tesla T4 (their records do not name the GPU). The E22, E22d and v8.4 notebooks clone this repository for the models, data and code of the accuracy study (`scripts/colab/final_imc_sweep.py`); every notebook writes its own code files with `%%writefile`, and the E22e and v8.4 notebooks list their SHA-256 at the top. The results stay in folders of my Google Drive (`PCM_StuckDrift`, the working name of E22, and `PCM_HybridCIM_v84`), and each notebook resumes after a disconnect from what is stored there. The ImageNet validation set comes from a Kaggle copy, with the `kaggle.json` of my account in the Drive folder of the accuracy study; `reports/e22/imagenet_val_fingerprint.json` and `imagenet_copies_check.json` record the copy, and the image subsets are drawn from it with fixed seeds. The code files here are those the notebooks wrote. The v8.4 records carry the hash of the code that produced them, and the run scripts refuse to add to a file written by other code. The stored notebooks keep the outputs of their last session.

## Recomputing

From the repository root, with the packages in `requirements.txt`:

```bash
# summaries of E22, E22d and E22e from their records (the first takes a few minutes)
python3 scripts/colab/e22/e22/e22_analyze.py reports/e22/e22_summary reports/e22/e22_anchor.jsonl reports/e22/e22a_primary.jsonl reports/e22/e22a_sens.jsonl reports/e22/e22b_primary.jsonl > /dev/null
python3 scripts/colab/e22/e22d/e22_analyze.py reports/e22/e22d/e22d_summary reports/e22/e22d/e22d_resnet.jsonl > /dev/null
python3 scripts/colab/e22/e22e/e22_analyze.py reports/e22/e22e/e22e_summary reports/e22/e22e/e22e_resnet.jsonl > /dev/null

# summary of the v8.4 runs (the decision rules of the runs)
python3 scripts/colab/v84/v84/p2v84_analyze.py --repo . --r50_run1 reports/v84/v84_r50_run1.jsonl --r50_run2 reports/v84/v84_r50_run2.jsonl --lenet reports/v84/v84_lenet.jsonl --json reports/v84/v84_summary.json > reports/v84/v84_summary.txt

# the analyses of scripts/analysis
bash scripts/analysis/make_values.sh

# figures 1 to 4 and 9 to 12 of the second set
bash scripts/figures_v2/make_figures_v2.sh > figures/v2/figure_scripts_output.txt
```

All three E22 analyses give the stored files byte for byte. The v8.4 analysis needs PyTorch installed, because its common module imports it, although it uses no PyTorch function; it gives the stored files except the last line of `v84_summary.txt`, which names the path in my Drive where the notebook wrote it. `scripts/analysis/v84_values.py` runs without PyTorch. The two make scripts give the stored text files and PNG files; the PDF files differ only in their creation date.

## Notes

- Rounding and intervals. The scripts in `scripts/analysis` compute every mean from the exact fractions of the stored accuracies and round half away from zero; the printout of the v8.4 analysis rounds binary floating-point values, so a few of its means end one unit lower in the second decimal. A value given as "at most" is an upper bound and is rounded up. Differences between allocations or readouts in the v8.4 runs are paired over seeds, with an interval that joins a t interval and a two-level bootstrap over seeds and images (the function `pdiff` of the v8.4 analysis); comparisons with the results of the accuracy study, which have no per-image records, and the comparisons of E22 use seed-paired t intervals.
- Residual of a cancelled cell (E22). A stuck-SET cell on the x64 digit holds 192 INT8 units; after its cancellation it leaves 192 (alpha(t) - 1), with alpha(t) = gamma(t) t^(-nu_x), where gamma(t) is t^0.10 for M1 and the measured gain for M2 (median over the layers of the defect-free evaluation, mean over the seeds).
- Two-level map. An estimate from the contents of the E9 address map and the measured macro area and read energy of E9.5: a 2-bit tag per entry and a word only for the entries that mix protected and unprotected weights, stored in macros of the present organization, with the energy scaled to first order at the present energy per macro read. The tag decoding, the counts the address-map unit would carry and the margin and read energy of the new words are not characterized.
- Whole channels of LeNet-5. The largest number of protected weights that whole input channels can hold within the budget of 3,074 weights is an exact 0/1 knapsack over the channels that hold a protected weight.
- Figures. Figures 9 to 11 of the second set draw the data of `figures/tvlsi/fig5_rom_margin`, `fig6_sram` and `fig7_cost` in one column (figure 10 is the same drawing at 600 dpi). They were made with matplotlib 3.11.2 and the Liberation Sans font (figure 12 with DejaVu Sans).
