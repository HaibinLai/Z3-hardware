<p align="center">
  <img src=".github/reciprocal.svg" alt="Z3-hardware — Verifying floating-point GPU RTL" width="960">
</p>

<p align="center">
  <a href="experiments/vortex_reciprocal/VX_rtu_recip-subnormal-fix.patch"><b>RTL patch</b></a> &nbsp;·&nbsp;
  <a href="#reproduce-the-worst-case"><b>Quick check</b></a> &nbsp;·&nbsp;
  <a href="experiments/vortex_reciprocal/results/certified-bounds.csv"><b>Exact bounds</b></a> &nbsp;·&nbsp;
  <a href="experiments/vortex_reciprocal/scripts/"><b>Proof scripts</b></a> &nbsp;·&nbsp;
  <a href="experiments/precision_gallery/"><b>Figure gallery</b></a> &nbsp;·&nbsp;
  <a href="README.zh-CN.md"><b>中文</b></a>
</p>

We found that the [Vortex GPU](https://github.com/vortexgpgpu/vortex/blob/127178d6375c3cb525e2c8af0c77b5f2d52ed93e/hw/rtl/rtu/VX_rtu_recip.sv)'s optional `DSP_SEED` reciprocal unit returned **NaN for 8,388,607 positive, finite FP32 inputs**. One example is `0x7f400000`. Its reciprocal needs a subnormal encoding, with eight zero exponent bits. The original circuit set all eight to one.

We [patched the SystemVerilog](experiments/vortex_reciprocal/VX_rtu_recip-subnormal-fix.patch) and used Z3 to prove a tight error bound on the model extracted from the RTL. **For every one of the 4,261,412,864 finite normal FP32 input patterns**, the repaired unit returns a finite, nonzero result. Its worst-case relative error is **2104243 / 2⁴³ ≈ 2.39225 × 10⁻⁷**. Input `0x7f7fe976` attains that bound.

![Original Vortex reciprocals fall below the exact curve, reach zero at 2¹²⁷ and then become NaN. Repaired outputs track the exact curve.](experiments/vortex_reciprocal/figures/reciprocal-output.png)

## What changed in the circuit

The ray tracing unit computes the reciprocal of each ray direction component. The original circuit packed tiny results as though they still had an implicit leading one. For the largest normal input exponent, the output exponent could also wrap around. The [repair](experiments/vortex_reciprocal/source/fixed/VX_rtu_recip.sv) rounds the fixed-point Newton–Raphson result directly into the subnormal range, once, with ties to even.

| FP32 input | [Original RTL](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv) | [Repaired RTL](experiments/vortex_reciprocal/source/fixed/VX_rtu_recip.sv) |
|---|---|---|
| `0x7ec00000` · 1.5 × 2¹²⁶ | `0x002aaaab` · about 50% error | `0x00555555` · error 2⁻²⁴ |
| `0x7f000000` · 2¹²⁷ | `0x00000000` · zero | `0x00400000` · exact |
| `0x7f400000` · 1.5 × 2¹²⁷ | `0x7faaaaab` · NaN | `0x002aaaab` · error 2⁻²³ |
| **`0x7f7fe976`** | `0x7f800b46` · NaN | **`0x002002d2`** · worst case after repair |

[Inspect the test vectors](experiments/vortex_reciprocal/results/probes/directed.json) or replay the [Z3 queries for the original and repaired circuits](experiments/vortex_reciprocal/results/edge-proofs/).

## Where the error first exceeds tolerance

The original RTL [lists a relative tolerance of 10⁻⁴](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv#L22) for the ray tracing unit. Starting at 2¹²⁶, the first input to exceed it is **`0x7e800347`**, just 839 FP32 steps later. Of the 8,388,608 positive FP32 inputs in [2¹²⁶, 2¹²⁷), **8,387,769** exceed the tolerance before repair and **zero** do afterward.

![Relative error divided by the RTU tolerance. Original results cross the threshold at step 839. The repaired results stay below it.](experiments/vortex_reciprocal/figures/reciprocal-tolerance.png)

The dots show Icarus Verilog simulations. The count combines a contiguous sweep of the first 8,192 inputs with [exhaustive Verilator results](experiments/vortex_reciprocal/variants/original/results/native-e253-partitions.tsv) for the remaining partitions. [Reproduce both plots](experiments/precision_gallery/README.md#reproduce-the-figures) or [explore five more experiments](experiments/precision_gallery/).

## What we proved

For input *x* and circuit output *y*, we measure relative error as |*xy* − 1| using exact arithmetic. Multiplying in FP32 could round away the very error we want to measure.

| Property | Guarantee | Evidence |
|---|---|---|
| Accuracy | The maximum over both signs and all normal input exponents is attained at `0x7f7fe976`. | [Exact results](experiments/vortex_reciprocal/results/summary.json) |
| Bit preservation | Every output bit stays the same for biased input exponents 1–252. The original policies for zeros, subnormal inputs, infinities and NaNs also stay intact. | [Bit-vector checks](experiments/vortex_reciprocal/results/semantic/) |
| Rounding | For exponents 253 and 254, the final packing stage rounds any 32-bit intermediate to nearest, ties to even. | [Packing proof](experiments/vortex_reciprocal/scripts/semantics.py) |
| Pipeline | With enable and mask held high, the output after five clock edges matches the input's reciprocal model even if the input changes every cycle. | [Pipeline check](experiments/vortex_reciprocal/variants/fixed/results/pipeline-summary.json) |

![Worst relative error by input range. The patch preserves normal results, fixes errors approaching 100% near underflow, and removes NaNs and zeros for the largest finite normal inputs.](experiments/vortex_reciprocal/figures/reciprocal-before-after-en.png)

**Could a better circuit reach 9 × 10⁻⁸ everywhere?** For input `0x7f7ffffc`, [Z3 rules out every finite FP32 output](experiments/vortex_reciprocal/results/quantization-summary.json) at that tolerance. Subnormal values are spaced too far apart. The repaired circuit's worst-case error is only [0.34% above the worst case for correctly rounded FP32 reciprocals](experiments/vortex_reciprocal/figures/reciprocal-quantization-floor-en.png). Individual results can still differ from correct rounding.

## Reproduce the worst case

On Linux or macOS, use Python 3 to check the published models and all 8,192 inputs in the partition containing the worst case. This path needs only Z3 and the files in this repository.

```bash
git clone https://github.com/HaibinLai/Z3-hardware.git
cd Z3-hardware/experiments/vortex_reciprocal
python3 -m venv .venv
.venv/bin/python -m pip install z3-solver==4.15.4.0
.venv/bin/python scripts/quickcheck.py
.venv/bin/python scripts/bounds.py --exponent 254 --index 1023
```

Look for `Source/model snapshots match; lightweight proof checks passed`, then these fields in the final JSON record.

```json
{
  "max_input": "7f7fe976",
  "max_abs_relative_error": "2104243/8796093022208",
  "outside": "unsat",
  "endpoints": "sat"
}
```

No input in this partition exceeds the bound, and both signed error extremes are reachable. The quick check regenerates local result files, including tracked timing data. The [full reproduction guide in Chinese](experiments/vortex_reciprocal/README.md) covers rebuilding the models and checking all 3,072 partitions.

## How the proof covers every normal input

1. **Extract the circuit.** Yosys with slang translates both RTL versions into transition relations. We [unroll five clock edges](experiments/vortex_reciprocal/scripts/rtl_model.py) and check the extracted output functions against those relations.
2. **Cover the input space.** We [enumerate every fraction](experiments/vortex_reciprocal/scripts/bounds.py) at biased exponents 127, 253 and 254, giving 25,165,824 positive inputs. Z3 checks that exponent scaling covers the remaining normal exponents and that changing the sign changes only the output sign.
3. **Cross-check the models.** We ran [50,331,648 input cases](experiments/vortex_reciprocal/results/summary.json) in Verilator across the two versions. All 25,165,824 repaired outputs matched the model bit for bit. The [solver replay](experiments/vortex_reciprocal/results/audit-summary.json) passed 9,253 of 9,253 queries.

The guarantee covers the `DSP_SEED` configuration of `VX_rtu_recip` at [Vortex commit 127178d](experiments/vortex_reciprocal/results/provenance.json) with our patch. Zero and subnormal **inputs** retain the original `+FLT_MAX` policy and fall outside the error bound. The proof trusts the HDL translation, Z3 and the enumeration scripts. It leaves arbitrary stalls, reset sequences and the rest of the GPU outside its scope.

## Other floating-point experiments

- **Vortex alignment.** We [proved the sticky-bit rule](results/vortex_tfr_sticky_matches_discarded_bits.smt2) for a hand-transcribed expression and checked the RTL on 10,000 vectors in each of [Icarus](results/vortex_iverilog.log) and [Verilator](results/vortex_verilator.log).
- **PyTorch and Ventus.** On a set of 625 four-term dot products, `torch.dot` and `torch.matmul` disagreed on [88 CPU cases](results/exhaustive_small_domain.json) and [88 V100 cases](results/pytorch_cuda_precision.json). The [Ventus comparison](results/ventus_tree_case.json) models the reduction order in source code. It assumes FP32 rounding at each stage.

See the [Chinese experiment notes](README.zh-CN.md) for the cross-entropy gradient example and setup instructions, and [third-party notices](THIRD_PARTY_NOTICES.md) for the Vortex license.
