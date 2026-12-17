# When do open GPU datapaths agree?

[Project home](../../README.md) · [中文说明](../../README.zh-CN.md#三款开源-gpu-的精度对照) · [Measurements](results/summary.json) · [Figure PDF](figures/rtl-comparison.pdf) · [Reproduce](#reproduce)

**The input order and exponent gap both matter.** The first example reproduces the repository’s [Ventus model witness](../../results/ventus_tree_case.json) in generated RTL. In the second, Ventus cancels the large terms first and preserves both ones. All three exact sums are 2.

| Input vector `a`, with `b = [1,1,1,1]` and `C = 0` | Vortex TFR, 24 bits | Ventus FP32 | Vortex TFR, 29 bits |
|---|---:|---:|---:|
| [2²⁴, 1, 1, −2²⁴] | **2** | 1 | **2** |
| [2²⁵, 1, −2²⁵, 1] | 0 | **2** | **2** |
| [2²⁵, 1, 1, −2²⁵] | 0 | 0 | **2** |

The bit counts refer to the Vortex alignment window. All inputs are exactly representable in both TF32 and FP32. Panel A counts exact sums. Panel B compares a separate GPU’s reciprocal instruction against its own emulator.

![Dot products across 12 permutations per exponent and reciprocal estimates across 64 Nyuzi lookup addresses.](figures/rtl-comparison.png)

## Dot products in Vortex and Ventus

We enumerated `a` over {−2²⁴, −1, 0, 1, 2²⁴}ⁿ, with all `bᵢ = 1` and `C = 0`. The reference sums integers exactly, then rounds once to binary32 using round-to-nearest, ties-to-even (RNE). The tree reference pairs opposite halves recursively, rounds each add to FP32 and adds `C` last. A match compares all 32 output bits.

| Terms | Inputs | RTL outputs agree | Differ | Vortex matches one rounding | Ventus matches one rounding | Ventus matches tree |
|---|---:|---:|---:|---:|---:|---:|
| [4](results/dot4.csv) | 625 | 537 | 88 | 625 | 537 | 625 |
| [8](results/dot8.csv.gz) | 390,625 | 267,849 | 122,776 | 390,625 | 267,849 | 390,625 |

Among the 18,733 eight-term vectors with exact sum zero, Vortex returns zero in every case. Ventus returns ±1 in 3,392 cases and ±2 in 192. The [zero-sum histogram](results/summary.json) records the count for each signed result.

The 88 differences in the first row compare two RTL outputs. The [earlier count of 88](../../results/exhaustive_small_domain.json) compares two PyTorch APIs. Equal counts alone say nothing about which cases differ.

**What changes with the input scale?** We replayed all [132 permutations from the CPU gallery](../precision_gallery/data/dot.csv) in RTL. In [the resulting trace](results/permutations.csv), `A` means 2ᵖ, `B` means −2ᵖ, and `1` means one. For each exponent from 19 to 29, there are 12 distinct orders. This sweep overlaps the four-term grid at *p* = 24. We report it separately.

For these 132 inputs, Ventus agrees bit for bit with both PyTorch APIs in the [arm64 CPU run](../precision_gallery/data/torch.json). Vortex agrees with that run on 104 inputs at 24 bits and 84 at 29 bits. The wider window improves agreement with the exact sum even as agreement with the CPU decreases.

- **Ventus** pairs lanes (0, 2) and (1, 3). In the first example, 2²⁴ + 1 rounds to 2²⁴, while −2²⁴ + 1 stays exact. Their sum is 1. Ventus returns 2 for **84/132** orders.
- **Vortex** aligns terms to the largest exponent before summation. At *p* = 25 the two ones fall below the 24-bit window. The sticky bit records discarded information but cannot reconstruct the sum after cancellation. With 24 bits, Vortex returns 2 for **72/132** orders. Changing only [`VX_CFG_TCU_ALIGN_BITS_TF32`](https://github.com/vortexgpgpu/vortex/blob/46238f47524bae3b4c08a38790d15ac23cea3d1c/VX_config.toml#L720-L733) to 29 on the December snapshot raises that to **132/132**. This width covers the largest exponent gap in this sweep. We did not measure area, power or timing.
- **Agreement can hide loss.** The two original configurations agree on 104 orders. On 40 of those, both return zero. This comparison tests numerical behavior under cancellation. Neither implementation is assumed to promise correct rounding of the entire dot product.

### How far does the wider window help?

We extended the sweep to *p* = 30–33 with [48 more RTL inputs](results/extended.csv). At *p* = 30, even the 29-bit window loses both ones in every order. The wider Vortex configuration returns zero in all 48 cases. Ventus preserves the exact sum in 16. We keep these inputs separate from the 132 cases with a CPU reference.

![The Vortex alignment window sets the first exponent at which every order loses both ones. The lower panels show bitwise disagreements and zero-sum results on the two finite grids.](figures/alignment.png)

[Vector PDF](figures/alignment.pdf) · [Plotting script](plot_alignment.py)

### RTL configuration

| Source | What we exercised |
|---|---|
| [Vortex 127178d](https://github.com/vortexgpgpu/vortex/blob/127178d6375c3cb525e2c8af0c77b5f2d52ed93e/hw/rtl/tcu/tfr/VX_tcu_fedp_tfr.sv) and [46238f4](https://github.com/vortexgpgpu/vortex/blob/46238f47524bae3b4c08a38790d15ac23cea3d1c/hw/rtl/tcu/tfr/VX_tcu_fedp_tfr.sv) | `VX_tcu_fedp_tfr` with TF32 multiplicands, FP32 addend and result, `W=25`, latency 4, `USE_DSP=0`, no masking, 16 or 64 threads for 4 or 8 terms. Both snapshots agree bit for bit on both grids and the sweep at the original width. The 29-bit run covers the four-term grid and sweep. |
| [Ventus 6811725](https://github.com/THU-DSP-LAB/ventus-gpgpu/blob/681172541a8a34ffb43c483a19c075acbc11a4eb/ventus/src/top/parameters.scala#L119-L127) and [728e92a](https://github.com/THU-DSP-LAB/ventus-gpgpu/tree/728e92a421ddbcb283dc8246f7b4be3dcb6609a5/dependencies) | Both pin [FPUv2 7ea30df](https://github.com/THU-DSP-LAB/fpuv2/blob/7ea30df00f9353f2e8645b32665b13f9b3f69e6d/src/main/scala/Tensor.scala#L87-L175) with [FuDian e1bd469](https://github.com/liuxd17thu/fudian/tree/e1bd4695ca7beb36a5ce7357e9527ad9e95b9ec1). [Emit.scala](Emit.scala) elaborates the common `TCDotProduct(n,8,24)` with `rm=0`. The [tensor array](https://github.com/THU-DSP-LAB/fpuv2/blob/7ea30df00f9353f2e8645b32665b13f9b3f69e6d/src/main/scala/Tensor.scala#L194-L224) uses four terms in the 8-thread configuration and eight in the default 32-thread configuration. |

[The shared bench](tb_dot.sv) checks that all low 13 fraction bits are zero before [packing TF32 into bits 18:0](https://github.com/vortexgpgpu/vortex/blob/127178d6375c3cb525e2c8af0c77b5f2d52ed93e/hw/rtl/tcu/tfr/VX_tcu_tfr_mul_f16.sv#L141-L151). It samples Vortex after four cycles and waits for the Ventus valid signal. Separate controls check each lane, fractional multiplication and nonzero `C`. The measurements cover final result bits with one request in flight and no backpressure. They leave exception flags, individual stage outputs, arbitrary inputs and full-GPU execution open.

## Nyuzi reciprocal estimates

We compared [Nyuzi’s SystemVerilog execute stage](https://github.com/jbush001/NyuziProcessor/blob/55b7220ab456e75359ac0184128920410b11ed3e/hardware/core/int_execute_stage.sv#L190-L215) with [the same commit’s C opcode handler](https://github.com/jbush001/NyuziProcessor/blob/55b7220ab456e75359ac0184128920410b11ed3e/tools/emulator/processor.c#L939-L948). Both evaluate `OP_RECIPROCAL`, an estimate. The question is whether the two implementations agree, independent of any tolerance for exact division.

| Positive FP32 inputs | Inputs tested | Bitwise matches | RTL zero | RTL NaN | RTL +∞ |
|---|---:|---:|---:|---:|---:|
| [2¹²⁵, 2¹²⁶) | 8,388,608 | 8,388,608 | 0 | 0 | 0 |
| [2¹²⁶, 2¹²⁷) | 8,388,608 | 131,072 | 131,072 | 0 | 0 |
| [2¹²⁷, 2¹²⁸) | 8,388,608 | **0** | 131,072 | **8,126,464** | 131,072 |

For input **`0x7f400000`**, the C handler returns `0x002a0000`, a finite subnormal. The RTL returns `0x7faa0000`, a NaN. For biased exponent 254 and a nonzero [ROM address](https://github.com/jbush001/NyuziProcessor/blob/55b7220ab456e75359ac0184128920410b11ed3e/hardware/core/reciprocal_rom.sv), the RTL’s eight-bit subtraction `253 − 254` wraps to 255. Addresses 1–62 supply nonzero fraction bits and produce NaNs. Address 63 supplies zero and produces infinity. Address 0 adds one to the exponent and yields zero.

The [RTL bench](tb_nyuzi.sv) drives 16 consecutive inputs per cycle. The [C harness](nyuzi_emu.c) calls the upstream static handler with gradual underflow enabled. Both traverse all **25,165,824** inputs and check that the output stays constant within each block of 2¹⁷ values. The [192-row trace](results/nyuzi.csv) stores the inclusive bounds and both outputs for each block. These results establish a discrepancy between the two implementations. They do not establish an ISA accuracy bound or apply Vortex’s ray-tracing tolerance to Nyuzi.

## Reproduce

Run from the repository root. The offline check uses Python 3.9+ and the standard library. It reads every recorded pair, recomputes the references and compares the counts and dot-product digests against [summary.json](results/summary.json). The eight-term CSV stores output pairs in `itertools.product((-16777216, -1, 0, 1, 16777216), repeat=8)` order, last lane varying fastest.

```sh
python3 experiments/gpu_alignment/alignment.py
# Optional figure rebuild with Matplotlib (tested with 3.9.4)
python3 experiments/gpu_alignment/plot.py
python3 experiments/gpu_alignment/plot_alignment.py
```

A full rebuild needs Git, curl, JDK 17, Python, a C/C++ toolchain, Make, Verilator and network access for sources and Maven dependencies. Tested on macOS arm64 with JDK 17, Mill 0.11.8, Chisel 6.4.0, firtool 1.62.0 and Verilator 5.054. Mill 0.11.8 failed with JDK 25 during our rebuild. Use JDK 17 for the commands below. The [script](run.sh) builds in a temporary directory and checks both sweeps and the two grids against the published results. It leaves the repository’s source checkouts untouched.

```sh
bash experiments/gpu_alignment/run.sh
```

## Next open GPU targets

These are source reviews. Only Vortex, Ventus and Nyuzi have simulation data here.

| Priority | Datapath | First check |
|---|---|---|
| 1 | [OpenGPU `Fp32EstimateLane`](https://github.com/OpenGPGPU/OpenGPU/blob/813b10ab49bbad81d2dabdf5b41b5ed217a17a34/src/main/scala/opengpu/core/execute/fpu/Fp32EstimateLane.scala) | Replay the same high-exponent inputs against the [RISC-V V `vfrec7.v` table](https://docs.riscv.org/reference/isa/unpriv/v-st-ext.html). Start with the specification’s `0x7f765432 → 0x00214000` example. Check result bits and flags against the ISA alongside [the upstream tests](https://github.com/OpenGPGPU/OpenGPU/blob/813b10ab49bbad81d2dabdf5b41b5ed217a17a34/src/test/scala/opengpu/core/execute/fpu/Fp32EstimateLaneSpec.scala). |
| 2 | [MIAOW `fpu_arith`](https://github.com/VerticalResearchGroup/miaow/blob/dbc5d7cc6e5fd58828239b59491eeb4f66503074/src/verilog/rtl/simf/fpu_arith.v) | Drive the [division unit](https://github.com/VerticalResearchGroup/miaow/blob/dbc5d7cc6e5fd58828239b59491eeb4f66503074/src/verilog/rtl/simf/fpu_div.v) with `1/x`. Confirm the rounding and denormal policy before comparing to a reference divider. |
| 3 | [VeriGPU `float_add_pipeline`](https://github.com/hughperkins/VeriGPU/blob/301c7cec9d5598d9c6854fac2314d7009f714760/src/float/float_add_pipeline.sv) and [`float_mul_pipeline`](https://github.com/hughperkins/VeriGPU/blob/301c7cec9d5598d9c6854fac2314d7009f714760/src/float/float_mul_pipeline.sv) | Use the [8/23-bit exponent and fraction parameters](https://github.com/hughperkins/VeriGPU/blob/301c7cec9d5598d9c6854fac2314d7009f714760/src/float/float_params.sv). Isolate ties and cancellation at individual add and multiply stages before composing a reduction. |
