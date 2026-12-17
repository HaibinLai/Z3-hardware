# OpenGPU FP32 reciprocal estimates

[Project home](../../README.md) · [中文说明](../../README.zh-CN.md#opengpu-倒数估算) · [Chisel patch](vfrec7.patch) · [Z3 queries](properties.smt2) · [Measurements](results/summary.json) · [Figure PDF](figures/vfrec7.pdf)

The [RISC-V V manual](https://github.com/riscv/riscv-isa-manual/blob/25d24b1fc683597bc58e384b61510392e8712a3d/src/unpriv/vector-common.adoc#L3638-L3664) gives a binary32 example for `vfrec7.v`. For `0x7f765432`, it specifies **`0x00214000`**, a finite subnormal. [OpenGPU’s original lane](https://github.com/OpenGPGPU/OpenGPU/blob/813b10ab49bbad81d2dabdf5b41b5ed217a17a34/src/main/scala/opengpu/core/execute/fpu/Fp32EstimateLane.scala#L75-L118) returns **`0x7f850000`**, a NaN. Both report zero exception flags.

The instruction computes a seven-bit estimate. We compare its specified output encoding and five `fflags` bits. A correctly rounded FP32 division would be a different reference.

![The original lane overflows early for small inputs. Large inputs lead to mispacked subnormals, NaNs and infinity. The patched lane follows the ISA estimate.](figures/vfrec7.png)

## Two failures in one lane

| Positive input, RNE | Original result | ISA and local patch | Original → expected flags |
|---|---|---|---|
| `0x001fffff` | +∞ | +∞ | `05 → 05` |
| `0x00200000` = 2⁻¹²⁸ | +∞ | `0x7f7f0000` | **`05 → 00`** |
| `0x00400000` = 2⁻¹²⁷ | `0x7eff0000` | `0x7eff0000` | `00 → 00` |
| `0x7e800000` = 2¹²⁶ | `0x007f0000` | `0x007f8000` | `00 → 00` |
| `0x7f765432` | `0x7f850000` (NaN) | `0x00214000` | `00 → 00` |
| `0x7f7fffff` | +∞ | `0x00200000` | `00 → 00` |

**A · Early overflow.** A subnormal input whose fraction starts with `01` has normalized biased exponent −1. Its reciprocal estimate has biased exponent 253 − (−1) = 254, which still fits. The original `normShift > 0` test takes the overflow path one exponent too early, setting overflow and inexact (`OF | NX`, hex `05`). The patch changes the threshold to `normShift > 1`.

**B · Subnormal packing.** Biased input exponents 253 and 254 yield normalized output exponents 0 and −1. The ISA restores the implicit leading bit and shifts the significand right by one or two bits. The original circuit concatenates the low eight exponent bits directly with the lookup result. At −1 the exponent wraps to 255. The patch packs these two cases explicitly and leaves both lookup tables unchanged.

## What Z3 established

[OpenGPU’s vector wrapper](https://github.com/OpenGPGPU/OpenGPU/blob/813b10ab49bbad81d2dabdf5b41b5ed217a17a34/src/main/scala/opengpu/core/vector/VectorFEstimateAlu.scala#L17-L39) instantiates `Fp32EstimateLane`. We elaborate one lane from [commit 813b10a](https://github.com/OpenGPGPU/OpenGPU/tree/813b10ab49bbad81d2dabdf5b41b5ed217a17a34), then elaborate it again with our local patch. The [comparison module](miter.sv) drives both with the same symbolic input, operation and rounding mode. Its independent reference implements the [reciprocal and reciprocal-square-root rules](https://github.com/riscv/riscv-isa-manual/blob/25d24b1fc683597bc58e384b61510392e8712a3d/src/unpriv/vector-common.adoc#L3514-L3664) and reads the two tables from that manual.

For each of RNE, RTZ, RDN, RUP and RMM, let `m` be the unsigned FP32 encoding with its sign bit cleared. The two original `vfrec7.v` mismatch sets are exact.

| Magnitude bits, inclusive | Encodings including both signs | Result mismatch | Flag mismatch |
|---|---:|:---:|:---:|
| `0x00200000…0x003fffff` | 4,194,304 | Yes | Yes |
| `0x7e800000…0x7f7fffff` | 33,554,432 | Yes | No |
| All other encodings | 4,257,218,560 | No | No |

**37,748,736 distinct encodings** produce an incorrect result in each mode. The 4,194,304 flag mismatches are a subset. These counts follow from the interval lengths and sign symmetry. We count each encoding once across modes.

Yosys translates the generated SystemVerilog and the reference into one transition relation. The [queries](properties.smt2) first check reachability of two witnesses. They then search for a handshake failure, any counterexample to either mismatch set, or any remaining difference after repair. [Z3 returned `sat` twice and `unsat` four times](results/proof.txt). The original `vfrsqrt7.v` control and both patched operations match the reference for all **2³² FP32 encodings** and the five rounding modes, including signed zeros, infinities and NaNs.

The proof covers a single accepted transaction and its registered response one edge later. Reset is inactive, input valid and output ready are high, and both tags are fixed to zero. The proof trusts the ISA transcription, Chisel/firtool, Yosys and Z3. It leaves stalls, vector masks, flag aggregation, dispatch and silicon execution outside its scope. The patch is local to this experiment.

## Simulation and independent checks

Verilator exercised **33,554,432 nonnegative encodings per instruction** under RNE. The three high-exponent blocks reuse the [Nyuzi input domain](../gpu_alignment/README.md#nyuzi-reciprocal-estimates). OpenGPU and Nyuzi have distinct instruction semantics.

| Biased exponent | Inputs | Original `vfrec7.v` result mismatches | Original flag mismatches | Patched mismatches |
|---:|---:|---:|---:|---:|
| 0 | 8,388,608 | 2,097,152 | 2,097,152 | 0 |
| 252 | 8,388,608 | 0 | 0 | 0 |
| 253 | 8,388,608 | 8,388,608 | 0 | 0 |
| 254 | 8,388,608 | 8,388,608 | 0 | 0 |

At exponent 254, the original returns **8,323,072 NaNs and 65,536 infinities**. The corresponding ISA estimates are finite and nonzero. The `vfrsqrt7.v` sweep has zero differences for both variants.

[The bench](simulate.cpp) visits each input and compresses consecutive identical output tuples into [inclusive ranges](results/ranges.csv). It also runs [440 directed transactions](results/probes.csv) across both signs, both operations and all five modes. [Spike’s FP32 instruction helpers](https://github.com/riscv-software-src/riscv-isa-sim/blob/129eaa195093de986dda812ba283f923f6883062/softfloat/fall_reciprocal.c) independently [match the reference](results/spike.txt) on all sweep and directed transactions. The [C harness](spike_check.c) calls the helpers directly, clearing flags before each input.

## Reproduce

From the repository root, verify the saved traces with Python 3.9+ and the standard library. [The checker](check.py) checks coverage and the recorded results at every normalized table boundary, including flag behavior and the manual’s example vectors. It verifies hashes of the recorded evidence. The optional plotting step uses Matplotlib.

```sh
python3 experiments/opengpu_estimates/check.py
python3 experiments/opengpu_estimates/plot.py
```

The [full rebuild](run.sh) downloads pinned sources, verifies input hashes, compiles both lanes in a temporary directory, compares traces byte for byte, runs Spike’s helpers and reruns Z3. It requires network access, curl, Git, patch, a JDK, Python, a C/C++ toolchain, Make, Verilator, Yosys and Z3. Tested on macOS arm64 with JDK 17, sbt 1.10.7, Scala 2.13.18, Chisel 7.15.0, firtool 1.158.0, Verilator 5.054, Yosys 0.72 and Z3 5.4.1.

```sh
bash experiments/opengpu_estimates/run.sh
# Alternative for YoWASP Yosys. Preserve the temporary directory for inspection.
KEEP_BUILD=1 YOSYS_BIN=yowasp-yosys bash experiments/opengpu_estimates/run.sh
```

The retained directory contains `orig.sv`, `fixed.sv`, `miter.smt2` and `combined.smt2`. Run `z3 combined.smt2` in that directory to replay the six queries. [prepare.py](prepare.py) selects the synthesizable modules, renames them to avoid collisions, and checks all 256 manual table entries against the offline checker’s midpoint calculations.

The RISC-V lookup data come from the [`vfrec7.v` table](https://github.com/riscv/riscv-isa-manual/blob/25d24b1fc683597bc58e384b61510392e8712a3d/src/unpriv/images/wavedrom/vfrec7.edn) and [`vfrsqrt7.v` table](https://github.com/riscv/riscv-isa-manual/blob/25d24b1fc683597bc58e384b61510392e8712a3d/src/unpriv/images/wavedrom/vfrsqrt7.edn) in the RISC-V Instruction Set Manual, RISC-V International, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The build converts them to SystemVerilog case statements.
