<p align="center">
  <img src=".github/reciprocal.svg" alt="Z3-hardware — Verifying floating-point GPU RTL" width="960">
</p>

<p align="center">
  <a href="experiments/vortex_reciprocal/VX_rtu_recip-subnormal-fix.patch"><b>RTL patch</b></a> &nbsp;·&nbsp;
  <a href="#reproduce-the-worst-case"><b>Quick check</b></a> &nbsp;·&nbsp;
  <a href="experiments/vortex_reciprocal/results/certified-bounds.csv"><b>Exact bounds</b></a> &nbsp;·&nbsp;
  <a href="experiments/vortex_reciprocal/scripts/"><b>Proof scripts</b></a> &nbsp;·&nbsp;
  <a href="experiments/precision_gallery/"><b>Seven figures</b></a> &nbsp;·&nbsp;
  <a href="README.zh-CN.md"><b>中文</b></a>
</p>

We found a bug in the [Vortex GPU’s optional FP32 reciprocal circuit](https://github.com/vortexgpgpu/vortex/blob/127178d6375c3cb525e2c8af0c77b5f2d52ed93e/hw/rtl/rtu/VX_rtu_recip.sv). With `DSP_SEED` enabled, it returned **zero for 2¹²⁷ and NaN for all 8,388,607 larger positive finite inputs**.

We [patched the SystemVerilog](experiments/vortex_reciprocal/VX_rtu_recip-subnormal-fix.patch) and verified the extracted RTL model with Z3 and exhaustive enumeration. **All 4,261,412,864 finite normal FP32 inputs now produce finite, nonzero results.** The worst relative error is exactly **2104243 / 2⁴³ ≈ 2.39225 × 10⁻⁷**, attained at `0x7f7fe976`.

[**A–D** · Vortex RTL](experiments/precision_gallery/README.md#vortex-rtl) &nbsp; / &nbsp; [**E–G** · Independent software experiments](experiments/precision_gallery/README.md#pytorch) &nbsp; / &nbsp; [**Download PDF**](experiments/precision_gallery/figures/overview.pdf)

![A–D show the Vortex reciprocal failure, the first tolerance violation, affected exponents and remaining rounding differences. E–G show a vanishing gradient, cancellation in a dot product and early termination of conjugate gradients.](experiments/precision_gallery/figures/overview.png)

## Seven experiments and their evidence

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

## What changed in the circuit

The ray tracing unit computes the reciprocal of each ray direction component. The original circuit packed tiny results as though they still had an implicit leading one. For the largest normal input exponent, the output exponent could also wrap around. The [repair](experiments/vortex_reciprocal/source/fixed/VX_rtu_recip.sv) rounds the fixed-point Newton–Raphson result directly into the subnormal range, once, with ties to even.

| FP32 input | [Original RTL](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv) | [Repaired RTL](experiments/vortex_reciprocal/source/fixed/VX_rtu_recip.sv) |
|---|---|---|
| `0x7ec00000` · 1.5 × 2¹²⁶ | `0x002aaaab` · about 50% error | `0x00555555` · error 2⁻²⁴ |
| `0x7f000000` · 2¹²⁷ | `0x00000000` · zero | `0x00400000` · exact |
| `0x7f400000` · 1.5 × 2¹²⁷ | `0x7faaaaab` · NaN | `0x002aaaab` · error 2⁻²³ |
| **`0x7f7fe976`** | `0x7f800b46` · NaN | **`0x002002d2`** · worst case after repair |

[Inspect the test vectors](experiments/vortex_reciprocal/results/probes/directed.json) or replay the [Z3 queries for the original and repaired circuits](experiments/vortex_reciprocal/results/edge-proofs/).

The [RTL comments](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv#L22) give a relative tolerance of 10⁻⁴ for the ray tracing unit. In [2¹²⁶, 2¹²⁷), **8,387,769 of 8,388,608** positive FP32 inputs exceed that threshold before repair and **zero** do afterward. We simulated the first 8,192 consecutive inputs in Icarus and checked the [Verilator extrema](experiments/vortex_reciprocal/variants/original/results/native-e253-partitions.tsv) for every remaining partition. This comparison measures the reciprocal alone.

## What we proved

For input *x* and circuit output *y*, we measure relative error as |*xy* − 1| using exact arithmetic. Multiplying in FP32 could round away the very error we want to measure.

| Property | Guarantee | Evidence |
|---|---|---|
| Accuracy | The maximum over both signs and all normal input exponents is attained at `0x7f7fe976`. | [Exact results](experiments/vortex_reciprocal/results/summary.json) |
| Bit preservation | Every output bit stays the same for biased input exponents 1–252. The original policies for zeros, subnormal inputs, infinities and NaNs also stay intact. | [Bit-vector checks](experiments/vortex_reciprocal/results/semantic/) |
| Rounding | For exponents 253 and 254, the final packing stage rounds any 32-bit intermediate to nearest, ties to even. | [Packing proof](experiments/vortex_reciprocal/scripts/semantics.py) |
| Pipeline | With enable and mask held high, the output after five clock edges matches the input's reciprocal model even if the input changes every cycle. | [Pipeline check](experiments/vortex_reciprocal/variants/fixed/results/pipeline-summary.json) |

[Worst error by input range](experiments/vortex_reciprocal/figures/reciprocal-before-after-en.png) · [Exact bounds for all 3,072 partitions](experiments/vortex_reciprocal/results/certified-bounds.csv)

**Could a better circuit reach 9 × 10⁻⁸ everywhere?** For input `0x7f7ffffc`, [Z3 rules out every finite FP32 output](experiments/vortex_reciprocal/results/quantization-summary.json) at that tolerance. Subnormal values are spaced too far apart. The repaired circuit's worst-case error is only [0.34% above the worst case for correctly rounded FP32 reciprocals](experiments/vortex_reciprocal/figures/reciprocal-quantization-floor-en.png). Individual results can still differ from correct rounding.

## How the proof covers every normal input

1. **Extract the circuit.** Yosys with slang translates both RTL versions into transition relations. We [unroll five clock edges](experiments/vortex_reciprocal/scripts/rtl_model.py) and check the extracted output functions against those relations.
2. **Cover the input space.** We [enumerate every fraction](experiments/vortex_reciprocal/scripts/bounds.py) at biased exponents 127, 253 and 254, giving 25,165,824 positive inputs. Z3 checks that exponent scaling covers the remaining normal exponents and that changing the sign changes only the output sign.
3. **Cross-check the models.** We ran [50,331,648 input cases](experiments/vortex_reciprocal/results/summary.json) in Verilator across the two versions. All 25,165,824 repaired outputs matched the model bit for bit. The [solver replay](experiments/vortex_reciprocal/results/audit-summary.json) passed 9,253 of 9,253 queries.

The guarantee covers the `DSP_SEED` configuration of `VX_rtu_recip` at [Vortex commit 127178d](experiments/vortex_reciprocal/results/provenance.json) with our patch. Zero and subnormal **inputs** retain the original `+FLT_MAX` policy and fall outside the error bound. The proof trusts the HDL translation, Z3 and the enumeration scripts. It leaves arbitrary stalls, reset sequences and the rest of the GPU outside its scope.

## Reproduce the worst case

With Python 3 on Linux or macOS, replay the banner example first. Then check all 8,192 inputs in the partition containing the repaired circuit’s worst case. These steps use the published models and require no GPU or HDL toolchain.

```bash
git clone https://github.com/HaibinLai/Z3-hardware.git
cd Z3-hardware/experiments/vortex_reciprocal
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

No input in this partition exceeds the bound, and both signed error extremes are reachable. The quick check regenerates local result files, including tracked timing data. The [full reproduction guide in Chinese](experiments/vortex_reciprocal/README.md) covers rebuilding the models and checking all 3,072 partitions.

## Other floating-point experiments

- **Vortex alignment.** We [proved the sticky-bit rule](results/vortex_tfr_sticky_matches_discarded_bits.smt2) for a hand-transcribed expression and checked the RTL on 10,000 vectors in each of [Icarus](results/vortex_iverilog.log) and [Verilator](results/vortex_verilator.log).
- **PyTorch and Ventus.** On a set of 625 four-term dot products, `torch.dot` and `torch.matmul` disagreed on [88 CPU cases](results/exhaustive_small_domain.json) and [88 V100 cases](results/pytorch_cuda_precision.json). The [Ventus comparison](results/ventus_tree_case.json) models the reduction order in source code. It assumes FP32 rounding at each stage.

See the [Chinese experiment notes](README.zh-CN.md) for the cross-entropy gradient example and setup instructions, and [third-party notices](THIRD_PARTY_NOTICES.md) for the Vortex license.
