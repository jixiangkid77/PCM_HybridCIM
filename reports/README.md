# Reports

One folder per step; the step table of the main `README.md` gives the scripts of each.

| Folder | Content |
|---|---|
| `accuracy` | accuracy of LeNet-5 and ResNet-50 under drift, and the tables made from it |
| `checks` | checks of the RTL and of the exported data before E3 |
| `e1_synthesis` | synthesis of the full design (12c) and the flip-flop census (E1e) |
| `e3`, `e4_e5` | synthesis with and without clock gating; gate-level simulation and power of these netlists |
| `12e_neurosim`, `e7_neurosim` | NeuroSim at 22 nm and at 130 nm |
| `12e_openram` | OpenRAM macros of the first design and the timing libraries |
| `e8_rom` | ROM and SRAM runs of E8: one folder per run with its `result.json`, `tb_meta.json` and summaries |
| `e8_logs` | the flow logs of E8 |
| `e8_6`, `e8_7` | energy and area of the E8 design; gate-level energy of the digital logic |
| `e9`, `e9_rom` | the 40-bit address map: AMU and final cost; ROM macros and their energy |
| `e10` | the 25 SRAM banks and the pool logic |
| `e22`, `v84` | runs with cells stuck in the SET state; runs of the noise models, recalibration and converter full scale |
| `e32`, `e35` | drift models and protection budget on ResNet-50; ten seeds and drift with the 5-bit converter |
| `e34`, `e34_verilator` | full inference of 100 images per model with Icarus Verilog and with Verilator |
| `e36` | the address map against a list of the protected weights |
| `e37` | the exact path on eight SRAM banks, map and list at 5 % and 20 % |
| `e38` | the exact path within its cycles at the slow corner; placement and routing |
| `e39` | the final design with other allocations of the protected weights; ROM macros with other contents |
| `e40` | placement of the protected weights of ResNet-50 under drift; protected weights per conversion for arrays of 25 to 256 rows |
| `e40_1` | placements of the protected weights of ResNet-50 chosen by a score and by a price per read |
| `e41` | the exact path for wider arrays against all weights digital |
| `e42` | the drift law: harm of the layers and of the placements, predictions, tests |
| `e42_1` | DenseNet-121, and the placements of the law on ResNet-50 |
| `e42_2` | ten new seeds for the placements of the law |
| `e43` | the placements of the law on the accelerator: choice, accuracy with the converter, function, energy |
| `e44` | the drift law behind converters on ResNet-50: record, check cells and self-tests of the sessions, analysis |
| `analysis` | analyses of the stored records |
