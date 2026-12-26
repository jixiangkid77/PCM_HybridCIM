# RTL

Design files lie in the folder of their step, testbenches and simulation models in its `tb` folder.

| Folder | Content |
|---|---|
| `src`, `tb` | the accelerator and its testbenches |
| `synth`, `stub` | the modules without simulation tasks for synthesis; black boxes of the memories and analog blocks |
| `e8` | address-map unit with separate tables, ROM macro models, two-cycle SRAM pool, conv1 cache |
| `e9` | address-map unit of the final map and the compute unit with it; `manifests`: md5 lists that the flows check first |
| `e10` | the SRAM pool as 25 single-port banks; `read_request.md`: when a bank is clocked; `manifests` |
| `e36` | the direct map, the correction list and the combiner with one hold register |
| `e37` | the exact path on eight banks: controller, map and pointer units, eight banks and multipliers in turns; 25 banks with the same control |
| `e38` | the final exact path: the first row of a step is read before its start; controller, map and pointer units, 25 banks with the same control |
| `e39` | the crossbar as an array of all weights at their places, a simulation model |
| `e41` | the exact path with free numbers of rows and banks, and all weights digital for comparison |
