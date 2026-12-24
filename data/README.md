# Data

| Folder | Content |
|---|---|
| `source_models` | the trained floating-point LeNet-5 models A and B (PyTorch state dicts) and their protection ratio per layer |
| `rtl_inputs_A`, `rtl_inputs_B` | quantized weights, activation scales, the protection split with the index of every weight, drift exponents |
| `rtl_inputs_A_v3`, `rtl_inputs_B_v3` | the inputs of the RTL: address-map tables per lane, pools of protected and unprotected weights, right shifts, bias, 100 MNIST test images |
| `rtl_inputs_common` | lookup tables of the drift model |
| `golden`, `golden_win` | golden outputs of every layer for image 1 and the classes of images 1 to 10 |
| `golden_imc_check`, `imc_check2` | the same outputs from the behavioral crossbar model |
| `p1_resnet50` | per-layer drift sensitivity of ResNet-50, which sets its layer-aware allocation |
