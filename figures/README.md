# Figures

| Folder | Content | Script |
|---|---|---|
| `v1` | figures 1 to 14 of the study (PNG and PDF, figure 1 also as SVG) | `scripts/figures/v1/make_figures.sh` |
| `short` | seven figures at their printed size, one column 3.5 in and the page width 7.16 in | `scripts/figures/short/make_figures_short.sh` |
| `v2` | figures 1 to 4 and 9 to 12 with the final address map and the stuck-SET runs; figures 5 to 8 are those of `v1` | `scripts/figures/v2/make_figures_v2.sh` |
| `v3` | figures 1, 3, 4, 5, 9 and 12 with changed labels and legends; the others are those of `v2` and `v1` | `scripts/figures/v3/make_figures_v3.sh` |
| `compact` | figures 1 to 7: the map word and the AMU in one figure, the rest from `v3` and `short` | `scripts/figures/compact/make_figures_compact.sh` |
| `e37` | figures 1, 2, 6 and 7 of the design with eight banks: datapath, map word with the turns of a step, energy per access, cost; figures 3 to 5 are those of `compact` | `scripts/figures/e37/make_figures_e37.sh` |
| `e38` | figures 2, 7 and 9 of the final design: map word with the turns of a step, cost, layout; the others are those of `e37` and `compact` | `scripts/figures/e38/make_figures_e38.sh` |
| `e39` | other allocations of the protected weights: need for protection per layer and against drift; bank rows per step of every allocation and energy of the eight that fit the final circuit (model A) | `scripts/figures/e39/make_figures_e39.sh` |
| `e40` | placement of the protected weights of ResNet-50: accuracy lost to drift against the protected share of the weights and of the weight reads | `scripts/figures/e40/make_figures_e40.sh` |
| `e40_1` | placements with a score and a price per read: accuracy lost to drift against the protected share of the weight reads | `scripts/figures/e40_1/make_figures_e40_1.sh` |
| `e41` | the exact path for arrays of 25 to 256 rows: banks, logic area, and energy per conversion against all weights digital | `scripts/figures/e41/make_figures_e41.sh` |
| `e42` | the drift law: one curve, its test on new cases, harm of the layers, loss against time | `scripts/figures/e42/make_figures_e42.sh` |
| `e42_1` | placements of the law: accuracy lost to drift against the protected share of the weight reads, ResNet-50 and DenseNet-121 | `scripts/figures/e42_1/make_figures_e42_1.sh` |
| `e42_2` | difference in accuracy between placements, seed by seed | `scripts/figures/e42_2/make_figures_e42_2.sh` |
| `e43` | the placements of the law on the accelerator: cost of the converter, loss to drift against energy | `scripts/figures/e43/make_figures_e43.sh` |
| `e44` | the drift law behind converters on ResNet-50: cost of each converter, loss to drift and prediction | `scripts/figures/e44/make_figures_e44.sh` |
| `core` | core figures of the final design: datapath of a step, word of the address map and storage per weight, address-map unit and exact path with the read timing of a ROM macro, turns of the longest step, cost of the protection; and the drift law (`law_*`): the law and its test, how much and where drift asks for protection, reads, converters, thirteen placements and energy on the accelerator, wider arrays | `scripts/figures/core/make_figures_core.sh` |

`figure_scripts_output.txt` in each folder is the printed output of its script: the numbers that the figures draw.
