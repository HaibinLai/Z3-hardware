# Floating-point precision in seven figures

[Project home](../../README.md) · [Vortex RTL](#vortex-rtl) · [PyTorch](#pytorch) · [Conjugate gradients](#conjugate-gradients) · [Reproduce the figures](#reproduce-the-figures)

[Combined figure (PNG)](figures/overview.png) · [Vector PDF](figures/overview.pdf) · [Plotting script](overview.py)

The first four figures examine the optional Vortex `DSP_SEED` reciprocal circuit. The last three show how rounding affects gradients, reductions and a solver's stopping decision. These software examples run independently of Vortex.

## Vortex RTL

### 1. Where does the reciprocal go wrong?

![The original reciprocal falls below the exact curve, reaches zero, then becomes NaN.](../vortex_reciprocal/figures/reciprocal-output.png)

At input 2¹²⁷ the original circuit returns zero. Every larger positive finite FP32 input returns NaN. The orange curve stops at zero because NaN has no position on the vertical axis. The count of 8,388,607 NaNs comes from the [complete Verilator sweep at biased exponent 254](../vortex_reciprocal/variants/original/results/native-e254-partitions.tsv).

[PDF](../vortex_reciprocal/figures/reciprocal-output.pdf) · [SVG](../vortex_reciprocal/figures/reciprocal-output.svg) · [RTL patch](../vortex_reciprocal/VX_rtu_recip-subnormal-fix.patch)

### 2. Which input first exceeds tolerance?

![Relative error crosses the RTU tolerance at step 839 above 2¹²⁶.](../vortex_reciprocal/figures/reciprocal-tolerance.png)

Each point shows the exact relative error |*xy* − 1| divided by the [RTU tolerance in the RTL comments](../vortex_reciprocal/source/original/VX_rtu_recip.sv#L22). Here *x* is an input and *y* is its simulated FP32 output. The comparison concerns this module alone.

| FP32 input | Steps above 2¹²⁶ | Original error | Repaired error |
|---|---:|---:|---:|
| `0x7e800346` | 838 | 9.99173 × 10⁻⁵ | 9.97949 × 10⁻⁹ |
| `0x7e800347` | 839 | 1.00037 × 10⁻⁴ | 1.00033 × 10⁻⁸ |

We simulated all 8,192 inputs in the first partition. In each of the [remaining 1,023 partitions](../vortex_reciprocal/variants/original/results/native-e253-partitions.tsv), even the largest signed error *xy* − 1 is below −10⁻⁴. That leaves exactly 839 inputs within tolerance in the original circuit. The [repaired extrema](../vortex_reciprocal/variants/fixed/results/native-e253-partitions.tsv) put all 8,388,608 inputs in [2¹²⁶, 2¹²⁷) within tolerance.

[PDF](../vortex_reciprocal/figures/reciprocal-tolerance.pdf) · [SVG](../vortex_reciprocal/figures/reciprocal-tolerance.svg) · [Testbench and count checks](../vortex_reciprocal/scripts/reciprocal_failure.py)

### 3. Which input bits matter?

![Original and repaired relative errors by biased exponent and fraction. The top two rows change.](figures/fp32-map.png)

Each grid samples 128 equally spaced fraction fields at each of six biased exponents. The two circuits receive the same 768 positive inputs. The sample excludes fraction zero, so the zero output at exactly 2¹²⁷ appears only in the first figure. The [separate bit-preservation check](../vortex_reciprocal/results/semantic/normal-path-bit-preservation.smt2) covers all fraction fields and both signs for exponents 1 through 252.

[PDF](figures/fp32-map.pdf) · [Simulation and plotting code](gallery.py)

### 4. Is the repaired result always correctly rounded?

![Signed distance of repaired results from correctly rounded FP32. The largest distance is one step in the three groups.](figures/ulp-distance.png)

No. In the three positive exponent groups shown, **75,587 of 25,165,824** outputs differ from correct rounding by one representable FP32 step. The bars count outputs below and above the reference separately. The right column counts exact matches. We use the difference between ordered FP32 encodings and a reference computed by integer division with ties to even. These counts give equal weight to each of the three groups.

[PDF](figures/ulp-distance.pdf) · [Full histograms](../vortex_reciprocal/results/summary.json) · [Reference calculation](../vortex_reciprocal/scripts/analyse.py)

## PyTorch

### 5. When does the target gradient become zero?

![Cross-entropy gradient divided by its reference oscillates and falls to zero at margin 16.64. The rewritten version stays near one.](figures/gradient.png)

For logits [0, −*m*] and target class 0, we differentiate with respect to the first logit. A ratio of one means agreement with the reference. In the recorded CPU sweep, the first sampled zero occurs at **16.64**. At *m* = 18 the gradient should be about −1.523 × 10⁻⁸. Evaluating the binary loss as `log1p(exp(z₁ − z₀))` preserves this small gradient. The reference uses 90-digit Decimal arithmetic at each actual FP32 input.

[PDF](figures/gradient.pdf) · [901 measurements](data/gradient.csv) · [Separate V100 measurements](../../results/pytorch_cuda_precision.json)

### 6. How much can input order change a dot product?

![For the same four terms, FP32 produces 2, 1 or 0 depending on their order and scale.](figures/cancellation.png)

Each column holds the four numbers fixed. Each row permutes them before taking their dot product with four ones. The exact answer is always 2. For *p* = 25, four orders return 2 and eight return 0. The absolute sum of the products divided by the exact result is 2ᵖ + 1 for every order in that column.

In this arm64 CPU run, `torch.dot` and `torch.matmul` agree on all 132 inputs, including the 48 cases where they miss the exact result. The [earlier 625-input experiment](../../results/exhaustive_small_domain.json) used a different domain and build. Its 88 disagreements concern the two APIs.

[PDF](figures/cancellation.pdf) · [132 measurements](data/dot.csv) · [CPU environment](data/torch.json) · [Replay these inputs on Vortex and Ventus RTL](../gpu_alignment/README.md)

## Conjugate gradients

### 7. Did the returned solution actually converge?

![At step 232 the FP32 recursive residual meets the target but the FP64 recomputation is 774 times too large.](figures/cg-residual.png)

We solve a five-point Poisson system with zero Dirichlet boundaries, no preconditioner, a zero initial guess and *b* = *A* **1**. The blue curve follows the FP32 residual vector updated by the solver. The orange curve recomputes *b* − *Ax* in FP64 using the current FP32 iterate. Both curves use FP64 norms divided by the norm of *b*. Recomputing the residual does not change the iteration.

At step 232, the recursive relative residual is 8.71 × 10⁻⁹ while the recomputed value is 7.74 × 10⁻⁶. The FP64 control meets the 10⁻⁸ target at step 231. Iteration counts can change with the reduction order.

[PDF](figures/cg-residual.pdf) · [NumPy experiment](gallery.py)

## Reproduce the figures

From the repository root, install Icarus Verilog with `iverilog` and `vvp` on PATH. We used Icarus 13.0 and Python 3.9.6 for the figures.

```bash
python3 -m venv .venv-figures
.venv-figures/bin/python -m pip install numpy==2.0.2 matplotlib==3.9.4
.venv-figures/bin/python experiments/vortex_reciprocal/scripts/reciprocal_failure.py
.venv-figures/bin/python experiments/precision_gallery/gallery.py
.venv-figures/bin/python experiments/precision_gallery/overview.py
```

The first script runs the two preprocessed RTL snapshots and checks the saved Verilator partition extrema. The second simulates the bit map, reads the published ULP histograms and CPU measurements, and runs both CG solves. The third script redraws panels A–G from the same inputs. In panel F, each bar counts how many of the 12 permutations give each result. All three scripts overwrite their respective figure files. For the complete Verilator sweep and Z3 checks, follow the [RTL reproduction guide](../vortex_reciprocal/README.md).

To repeat the CPU measurements, run the following in a Python environment with PyTorch. We used [PyTorch 2.15.0 on arm64](data/torch.json) with one thread. The commands keep the new measurements separate from the published data.

```bash
python3 experiments/precision_gallery/collect_torch.py /tmp/precision-rerun
diff -u experiments/precision_gallery/data/gradient.csv /tmp/precision-rerun/gradient.csv
diff -u experiments/precision_gallery/data/dot.csv /tmp/precision-rerun/dot.csv
```
