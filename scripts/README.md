# Scripts

One folder per step; the step table of the main `README.md` gives the results of each. Run every command from the repository root.

| Folder | Content |
|---|---|
| `accuracy` | LeNet-5 accuracy with the behavioral crossbar (`imc_vec.py`, `imc_torch.py`, `run_lenet_*.py`) and the accuracy tables |
| `data` | quantization (`02`), protection split (`03`), drift exponents (`04`), checks (`05`, `06`, `verify_*`), golden outputs (`gen_*_golden_v3.py`), lookup tables |
| `colab` | notebooks and code of the runs on Google Colab: the accuracy study, `e22`, `v84`, `e32`, `e35`, `e40`, `e40_1`, `e42_1`, `e42_2`, `e44` |
| `e1_e3` | synthesis of the full design (12c), flip-flop census (E1e), synthesis with and without clock gating (E3) |
| `e4_e5` | gate-level simulation of the full design (E4) and its power (E5) |
| `e7` | NeuroSim crossbar at 130 nm |
| `e8/setup` | tool checks, macro footprints, lookup traces, ROM contents (E8.1 to E8.3) |
| `e8/rom_margin` | organization and read margins of the ROM macros, Monte Carlo (E8.4a, E8.4d); `e8_4_rom_bench.py` is the bench of all ROM runs |
| `e8/rom_energy` | ROM energy, parked macros, corners (E8.4b, E8.4e, E8.5d, E8.5f, E8.5g, E8.6a) |
| `e8/sram` | SRAM macros: route correction, sense-side precharge, energy, corners (E8.4c, E8.4e, E8.4f) |
| `e8/amu` | address-map unit, two-cycle SRAM read, conv1 cache (E8.5, E8.5b, E8.5c, E8.5e) |
| `e8/cost` | energy and area of the E8 design, gate-level energy of the logic (E8.6, E8.7) |
| `e9` | the 40-bit address map: tables, ROM macros, ROM energy, AMU, final cost (E9.0 to E9.5) |
| `e10` | the SRAM as 25 single-port banks (E10.0 to E10.2) |
| `e34` | full inference of 100 images per model on the RTL |
| `e36` | the address map against a list of the protected weights |
| `e37` | the exact path on eight SRAM banks, map and list at 5 % and 20 % |
| `e38` | the exact path within its cycles at the slow corner; placement and routing |
| `e39` | the final design with other allocations of the protected weights; ROM macros with other contents |
| `e41` | the exact path for arrays of 25 to 256 rows |
| `e42` | the drift law: harm of every weight, tests, placements |
| `e43` | the placements of the law on the accelerator: choice and accuracy (LeNet-5), runs on the final circuit, summary |
| `openram_lib` | what the timing libraries of OpenRAM charge for a read |
| `analysis` | analyses of the stored records |
| `figures` | the scripts of the figure sets, one folder per set, each with its `make_figures*.sh` |
