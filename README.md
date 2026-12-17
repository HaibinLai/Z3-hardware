<p align="center">
  <img src=".github/hardware.svg" alt="Z3-hardware · Floating-point verification for GPU RTL" width="1120">
</p>

<p align="center">
  <a href="#precision-across-open-gpus"><b>GPUs</b></a> &nbsp;·&nbsp;
  <a href="#opengpu-reciprocal-estimate"><b>OpenGPU</b></a> &nbsp;·&nbsp;
  <a href="#vortex-reciprocal"><b>Vortex</b></a> &nbsp;·&nbsp;
  <a href="#seven-experiments-and-their-evidence"><b>Gallery</b></a> &nbsp;·&nbsp;
  <a href="#reproduce-the-results"><b>Replay</b></a> &nbsp;·&nbsp;
  <a href="README.zh-CN.md"><b>中文</b></a>
</p>

We [fixed a Vortex reciprocal circuit](#vortex-reciprocal) that returned NaN for **8,388,607 positive finite FP32 inputs**. In [OpenGPU](#opengpu-reciprocal-estimate), we found two reciprocal estimate errors affecting **37,748,736 FP32 encodings**. We verified both local repairs with Z3. Our dot-product experiments with Vortex and Ventus show how **two GPUs can agree on the wrong sum**.

## Precision across open GPUs

Take the dot product of `[2²⁵, 1, 1, −2²⁵]` with four ones. The exact sum is **2**. Both RTL simulations return **0**. Swap the last two terms and Ventus returns **2**, while Vortex still returns **0**. Every input fits exactly in both TF32 and FP32.

![Two input orders with exact sum 2. The default Vortex circuit returns zero for both. Ventus returns zero for one and two for the other. Widening Vortex’s alignment window shifts the failure from exponent 25 to 30. The lower panels compare four- and eight-term grids.](experiments/gpu_alignment/figures/alignment.png)

[**Figure PDF**](experiments/gpu_alignment/figures/alignment.pdf) · [132 cases](experiments/gpu_alignment/results/permutations.csv) · [48 extra cases](experiments/gpu_alignment/results/extended.csv) · [Methods](experiments/gpu_alignment/README.md)

**Why order matters.** Ventus adds lanes (0, 2) and (1, 3) first. After the swap, one pair cancels and the other gives 1 + 1. Vortex aligns all terms to the largest exponent before adding. For inputs ±2ᵖ and two ones, widening the alignment window from 24 to 29 bits moves the first loss of both ones from *p* = 25 to *p* = 30.

<details>
<summary><b>Input grids and CPU comparison</b></summary>

We simulated Vortex TFR and the RTL generated from Ventus FPUv2. We tried every four- and eight-term vector over {−2²⁴, −1, 0, 1, 2²⁴}, with all multipliers set to one and the addend set to zero. On these two grids, Vortex matches the exact sum rounded once to FP32. Ventus matches the [tree model](experiments/gpu_alignment/alignment.py) with FP32 rounding after each addition.

| Terms | Inputs | Identical output bits | Different output bits |
|---|---:|---:|---:|
| [4](experiments/gpu_alignment/results/dot4.csv) | 625 | 537 | **88** |
| [8](experiments/gpu_alignment/results/dot8.csv.gz) | 390,625 | 267,849 | **122,776** |

In the separate [132-case sweep](experiments/gpu_alignment/results/permutations.csv) at *p* = 19–29, the two default circuits agree 104 times. **In 40 of those cases, both return zero.** Ventus matches the [arm64 PyTorch run](experiments/precision_gallery/data/dot.csv) on all 132 inputs, including 48 where both miss the exact sum. Widening the Vortex window raises its exact count from 72 to 132. The [48 extra cases](experiments/gpu_alignment/results/extended.csv) at *p* = 30–33 compare RTL only.

These rates describe the tested modules and input sets. They do not establish an accuracy guarantee for either GPU.

</details>

<details>
<summary><b>Nyuzi · RTL vs. C emulator</b></summary>

On input `0x7f400000`, the Nyuzi C emulator returns a finite subnormal (`0x002a0000`) and the RTL returns NaN (`0x7faa0000`). We checked [25,165,824 positive inputs](experiments/gpu_alignment/results/nyuzi.csv) for the same reciprocal estimate instruction. All 8,388,608 inputs with biased exponent 254 produced different output bits.

![Panel A compares the original 132 dot products. Panel B shows the Nyuzi lookup addresses where the RTL and C emulator disagree.](experiments/gpu_alignment/figures/rtl-comparison.png)

[Module configuration](experiments/gpu_alignment/README.md#nyuzi-reciprocal-estimates) · [Measurements](experiments/gpu_alignment/results/summary.json) · [Figure PDF](experiments/gpu_alignment/figures/rtl-comparison.pdf) · [Next GPU targets](experiments/gpu_alignment/README.md#next-open-gpu-targets)

</details>

## OpenGPU reciprocal estimate

The [RISC-V V manual](https://github.com/riscv/riscv-isa-manual/blob/25d24b1fc683597bc58e384b61510392e8712a3d/src/unpriv/vector-common.adoc#L3638-L3664) gives a test case for `vfrec7.v`. For input `0x7f765432`, the specified FP32 estimate is **`0x00214000`**, a finite subnormal. [OpenGPU’s lane](https://github.com/OpenGPGPU/OpenGPU/blob/813b10ab49bbad81d2dabdf5b41b5ed217a17a34/src/main/scala/opengpu/core/execute/fpu/Fp32EstimateLane.scala#L75-L118) returns **`0x7f850000`**, a NaN, with no exception flags.

![OpenGPU reciprocal estimates. Small inputs overflow one exponent too early. Large inputs produce mispacked subnormals, NaNs or infinity. The local patch matches the RISC-V table.](experiments/opengpu_estimates/figures/vfrec7.png)

**Z3 identified exactly 37,748,736 FP32 encodings with incorrect results**, counting both signs. The same inputs fail in each of the five rounding modes. Our [local Chisel patch](experiments/opengpu_estimates/vfrec7.patch) corrects the overflow threshold and restores the leading bit before shifting subnormal results.

| Input magnitude | Incorrect results | Incorrect flags | After patch |
|---|---:|---:|---:|
| 2⁻¹²⁸ ≤ abs(x) < 2⁻¹²⁷ | 4,194,304 | 4,194,304 | 0 |
| 2¹²⁶ ≤ abs(x) < 2¹²⁸ | 33,554,432 | 0 | 0 |

For one accepted request without stalls, Z3 verified that **all 2³² input encodings** produce the specified estimate and flags after repair. The reciprocal square root `vfrsqrt7.v` already matched. We also checked the reference against Spike’s FP32 helpers on [67,108,864 sweep transactions and 440 directed tests](experiments/opengpu_estimates/results/spike.txt).

[**Figure PDF**](experiments/opengpu_estimates/figures/vfrec7.pdf) · [Traces](experiments/opengpu_estimates/results/) · [Z3 queries](experiments/opengpu_estimates/properties.smt2) · [Proof results](experiments/opengpu_estimates/results/proof.txt) · [Reproduce](experiments/opengpu_estimates/README.md#reproduce)

## Vortex reciprocal

The [optional Vortex `DSP_SEED` circuit](https://github.com/vortexgpgpu/vortex/blob/127178d6375c3cb525e2c8af0c77b5f2d52ed93e/hw/rtl/rtu/VX_rtu_recip.sv) returns **zero at 2¹²⁷** and **NaN for every larger positive finite FP32 input**. Our SystemVerilog patch fixes exponent wraparound and rounds tiny results directly into the subnormal range.

> **Verified bound** · All **4,261,412,864** normal FP32 inputs yield finite, nonzero outputs after repair. The maximum relative error is **2104243 / 2⁴³ ≈ 2.39225 × 10⁻⁷**, attained at `0x7f7fe976`.

[**RTL patch**](experiments/vortex_reciprocal/VX_rtu_recip-subnormal-fix.patch) · [Proof scripts](experiments/vortex_reciprocal/scripts/) · [3,072 exact bounds](experiments/vortex_reciprocal/results/certified-bounds.csv) · [Replay with Z3](#reproduce-the-results)

<details>
<summary><b>Four inputs before and after repair</b></summary>

The ray tracing unit computes the reciprocal of each ray direction component. The original circuit packed tiny results as though they still had an implicit leading one. For the largest normal input exponent, the output exponent could also wrap around. The [repair](experiments/vortex_reciprocal/source/fixed/VX_rtu_recip.sv) rounds the fixed-point Newton–Raphson result directly into the subnormal range, once, with ties to even.

| FP32 input | [Original RTL](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv) | [Repaired RTL](experiments/vortex_reciprocal/source/fixed/VX_rtu_recip.sv) |
|---|---|---|
| `0x7ec00000` · 1.5 × 2¹²⁶ | `0x002aaaab` · about 50% error | `0x00555555` · error 2⁻²⁴ |
| `0x7f000000` · 2¹²⁷ | `0x00000000` · zero | `0x00400000` · exact |
| `0x7f400000` · 1.5 × 2¹²⁷ | `0x7faaaaab` · NaN | `0x002aaaab` · error 2⁻²³ |
| `0x7f7fe976` | `0x7f800b46` · NaN | `0x002002d2` · worst case after repair |

[Inspect the test vectors](experiments/vortex_reciprocal/results/probes/directed.json) or replay the [Z3 queries for the original and repaired circuits](experiments/vortex_reciprocal/results/edge-proofs/).

The [RTL comments](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv#L22) give a relative tolerance of 10⁻⁴ for the ray tracing unit. In [2¹²⁶, 2¹²⁷), **8,387,769 of 8,388,608** positive FP32 inputs exceed that threshold before repair and **zero** do afterward. We simulated the first 8,192 consecutive inputs in Icarus and checked the [Verilator extrema](experiments/vortex_reciprocal/variants/original/results/native-e253-partitions.tsv) for every remaining partition. This comparison measures the reciprocal alone.

</details>

<details>
<summary><b>Proof method and scope</b></summary>

For input *x* and circuit output *y*, we measure relative error as |*xy* − 1| using exact arithmetic. Multiplying in FP32 could round away the very error we want to measure.

| Property | Guarantee | Evidence |
|---|---|---|
| Accuracy | The maximum over both signs and all normal input exponents is attained at `0x7f7fe976`. | [Exact results](experiments/vortex_reciprocal/results/summary.json) |
| Bit preservation | Every output bit stays the same for biased input exponents 1–252. The original policies for zeros, subnormal inputs, infinities and NaNs also stay intact. | [Bit-vector checks](experiments/vortex_reciprocal/results/semantic/) |
| Rounding | For exponents 253 and 254, the final packing stage rounds any 32-bit intermediate to nearest, ties to even. | [Packing proof](experiments/vortex_reciprocal/scripts/semantics.py) |
| Pipeline | With enable and mask held high, the output after five clock edges matches the input's reciprocal model even if the input changes every cycle. | [Pipeline check](experiments/vortex_reciprocal/variants/fixed/results/pipeline-summary.json) |

[Worst error by input range](experiments/vortex_reciprocal/figures/reciprocal-before-after-en.png) · [Exact bounds for all 3,072 partitions](experiments/vortex_reciprocal/results/certified-bounds.csv)

**Could a better circuit reach 9 × 10⁻⁸ everywhere?** For input `0x7f7ffffc`, [Z3 rules out every finite FP32 output](experiments/vortex_reciprocal/results/quantization-summary.json) at that tolerance. Subnormal values are spaced too far apart. The repaired circuit's worst-case error is only [0.34% above the worst case for correctly rounded FP32 reciprocals](experiments/vortex_reciprocal/figures/reciprocal-quantization-floor-en.png). Individual results can still differ from correct rounding.

### How the proof covers every normal input

1. **Extract the circuit.** Yosys with slang translates both RTL versions into transition relations. We [unroll five clock edges](experiments/vortex_reciprocal/scripts/rtl_model.py) and check the extracted output functions against those relations.
2. **Cover the input space.** We [enumerate every fraction](experiments/vortex_reciprocal/scripts/bounds.py) at biased exponents 127, 253 and 254, giving 25,165,824 positive inputs. Z3 checks that exponent scaling covers the remaining normal exponents and that changing the sign changes only the output sign.
3. **Cross-check the models.** We ran [50,331,648 input cases](experiments/vortex_reciprocal/results/summary.json) in Verilator across the two versions. All 25,165,824 repaired outputs matched the model bit for bit. The [solver replay](experiments/vortex_reciprocal/results/audit-summary.json) passed 9,253 of 9,253 queries.

The guarantee covers the `DSP_SEED` configuration of `VX_rtu_recip` at [Vortex commit 127178d](experiments/vortex_reciprocal/results/provenance.json) with our patch. Zero and subnormal **inputs** retain the original `+FLT_MAX` policy and fall outside the error bound. The proof trusts the HDL translation, Z3 and the enumeration scripts. It leaves arbitrary stalls, reset sequences and the rest of the GPU outside its scope.

</details>

## Seven experiments and their evidence

[Panels A–D](experiments/precision_gallery/README.md#vortex-rtl) show where the Vortex reciprocal fails and how much rounding error remains. [Panels E–G](experiments/precision_gallery/README.md#pytorch) show three independent software experiments on gradients, dot products and solver convergence.

![A–D show the Vortex reciprocal failure, the first tolerance violation, affected exponents and remaining rounding differences. E–G show a vanishing gradient, cancellation in a dot product and early termination of conjugate gradients.](experiments/precision_gallery/figures/overview.png)

[**Figure PDF**](experiments/precision_gallery/figures/overview.pdf) · [Individual figures and data](experiments/precision_gallery/) · [Rebuild the gallery](experiments/precision_gallery/README.md#reproduce-the-figures)

<details>
<summary><b>A–G · Figures, data and code</b></summary>

| Full-size figure | What to look for | Evidence |
|---|---|---|
| [A · Reciprocal](experiments/vortex_reciprocal/figures/reciprocal-output.png) | The original circuit returns NaN for `0x7f400000`. The repaired one returns `0x002aaaab`. | [RTL counts](experiments/vortex_reciprocal/variants/original/results/native-e254-partitions.tsv) |
| [B · Tolerance](experiments/vortex_reciprocal/figures/reciprocal-tolerance.png) | At `0x7e800347`, 839 steps above 2¹²⁶, the original error first exceeds 10⁻⁴. | [Boundary check](experiments/vortex_reciprocal/scripts/reciprocal_failure.py) |
| [C · Input bits](experiments/precision_gallery/figures/fp32-map.png) | The sampled outputs change at biased exponents 253 and 254. For 1–252, Z3 verifies bitwise agreement. | [Z3 query](experiments/vortex_reciprocal/results/semantic/normal-path-bit-preservation.smt2) |
| [D · Rounding](experiments/precision_gallery/figures/ulp-distance.png) | In the three exponent groups shown, 75,587 repaired outputs differ from correct rounding by one FP32 step. None differ by more. | [Histograms](experiments/vortex_reciprocal/results/summary.json) |
| [E · Gradient](experiments/precision_gallery/figures/gradient.png) | The FP32 target gradient first reaches zero at margin 16.64 in the PyTorch CPU sweep. The `log1p` rewrite keeps it nonzero. | [901 margins](experiments/precision_gallery/data/gradient.csv) |
| [F · Dot product](experiments/precision_gallery/figures/cancellation.png) | At *p* = 25, eight permutations return 0 and four return the exact sum of 2. | [132 inputs](experiments/precision_gallery/data/dot.csv) |
| [G · Convergence](experiments/precision_gallery/figures/cg-residual.png) | The FP32 solver stops at iteration 232. Recomputing the residual in FP64 gives 774× the target. | [NumPy code](experiments/precision_gallery/gallery.py) |

[Reproduce the figures](experiments/precision_gallery/README.md#reproduce-the-figures) · [Regenerate the combined plot](experiments/precision_gallery/overview.py)

</details>

## Reproduce the results

Check the recorded RTL outputs with Python 3.9+ and the standard library. No GPU is required.

```bash
git clone https://github.com/HaibinLai/Z3-hardware.git
cd Z3-hardware
python3 experiments/gpu_alignment/alignment.py
python3 experiments/opengpu_estimates/check.py
```

The offline checks recompute references and verify the recorded traces. To rebuild the circuits, see [Vortex, Ventus and Nyuzi](experiments/gpu_alignment/README.md#reproduce) or [OpenGPU with Spike and Z3](experiments/opengpu_estimates/README.md#reproduce).

<details>
<summary><b>Replay the worst case with Z3</b></summary>

From the repository root on Linux or macOS, check one counterexample and the 8,192 inputs in the worst-case partition. This uses the published RTL models. The quick check rewrites local timing data.

```bash
cd experiments/vortex_reciprocal
python3 -m venv .venv
.venv/bin/python -m pip install z3-solver==4.15.4.0

# Check that each recorded output is reachable and unique.
for version in original fixed; do
  .venv/bin/z3 "results/edge-proofs/${version}-7f400000-attainable.smt2"
  .venv/bin/z3 "results/edge-proofs/${version}-7f400000-mismatch.smt2"
done

.venv/bin/python scripts/quickcheck.py
.venv/bin/python scripts/bounds.py --exponent 254 --index 1023
```

Each pair should print `sat` followed by `unsat`. For input `0x7f400000`, the only possible outputs under the recorded conditions are `0x7faaaaab` (original) and `0x002aaaab` (repaired), respectively. The final command reports these fields for the worst-case partition.

```json
{
  "max_input": "7f7fe976",
  "max_abs_relative_error": "2104243/8796093022208",
  "outside": "unsat",
  "endpoints": "sat"
}
```

No input in this partition exceeds the bound, and both signed error extremes are reachable. The [full reproduction guide in Chinese](experiments/vortex_reciprocal/README.md) covers rebuilding the models and checking all 3,072 partitions.

</details>

<details>
<summary><b>Vortex alignment and PyTorch tests</b></summary>

- **Vortex alignment.** We [proved the sticky-bit rule](results/vortex_tfr_sticky_matches_discarded_bits.smt2) for a hand-transcribed expression and checked the RTL on 10,000 vectors in each of [Icarus](results/vortex_iverilog.log) and [Verilator](results/vortex_verilator.log).
- **PyTorch.** In a separate software comparison on the four-term grid, `torch.dot` and `torch.matmul` disagreed on [88 CPU cases](results/exhaustive_small_domain.json) and [88 V100 cases](results/pytorch_cuda_precision.json).

</details>

[中文实验记录](README.zh-CN.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)
