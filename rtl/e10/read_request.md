# Read request of the 25 SRAM banks

A bank of the pool (`sram_pool_25bank_2c_cg.v`) is clocked through its clock gate whenever its read request is set. In the
RTL as released, the request of a bank is the in-range assignment bit of the lanes whose protected weights the bank holds,
and it stays set for every cycle in which the address-map unit presents those bits. With the compile option
`-DE85C_READ_ONCE`, the request is in addition qualified by the datapath start, so that a bank is clocked at most once per
step, on the edge after the start. I added the option in E8.5c to check that one read per step suffices: the pool then holds
each read for one cycle only, and the results stay correct only if the combiner takes the SRAM sum in exactly the cycle the
two-cycle read delivers it. The header comments of `rtl/e8/pcm_imc_unit_e8s.v`, `rtl/e8/pcm_imc_unit_e8c.v`,
`rtl/e9/pcm_imc_unit_e9.v` and `rtl/e10/pcm_imc_unit_e10n.v` still call it a verification mode ("simulation only, off by
default").

The qualified request is the one the bank energy assumes. Every energy run of the banks, the pool logic and the address-map
unit sets the option:

| run | script | records |
|---|---|---|
| E9.1, address-map unit in the full inference (RTL), modes `normal` and `once` | `scripts/e9/e9_1_amu_rtl.sh` | `reports/e9/e9_1/` |
| E9.4, address-map unit at gate level, modes `normal` and `once` | `scripts/e9/e9_4_amu_energy.sh` | `reports/e9/e9_4/` |
| E10.2c, pool logic at gate level, modes `cache` and `conce` | `scripts/e10/e10_2c_pool_energy.sh` | `reports/e10/e10_2c/` |

With the option, the banks are read 267,143 times per inference for model A and 205,664 times for model B (gates G4 of E9.1
and G3 of E10.2c); without it, 8,748,261 and 7,144,748 times. The bank energy and the pool-logic energy that I report are
those of the option (`reports/e10/e10_2c/e10_2c_summary.txt`, section "for E10.2b"). In both modes the inference results
and the E8.2 and E8.5 traces are identical to those of E8.5c (gates G2 of E9.1 and E10.2c), and so are the outputs of the
gate-level runs of the address-map unit and of the pool logic. The whole-chip gate-level run of E8.7, which gives the energy
of the digital periphery, was made without the option; its netlist has the pool as a black box.
