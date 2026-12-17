<p align="center">
  <img src=".github/hardware.svg" alt="Z3-hardware · GPU RTL 浮点精度验证" width="1120">
</p>

<p align="center">
  <a href="#四款开源-gpu-的精度对照"><b>GPU</b></a> &nbsp;·&nbsp;
  <a href="#opengpu-倒数估算"><b>OpenGPU</b></a> &nbsp;·&nbsp;
  <a href="#vortex-倒数电路"><b>Vortex</b></a> &nbsp;·&nbsp;
  <a href="#七张图看浮点误差"><b>组图</b></a> &nbsp;·&nbsp;
  <a href="#快速复验"><b>复验</b></a> &nbsp;·&nbsp;
  <a href="README.md"><b>English</b></a>
</p>

我们[修复了 Vortex 倒数电路](#vortex-倒数电路)中导致 **8,388,607 个正有限 FP32 输入返回 NaN** 的错误，并用 Z3 和分区穷举验证了修复。我们还在 [OpenGPU](#opengpu-倒数估算) 上定位并修复了两处影响 **37,748,736 个 FP32 输入编码**的倒数估算错误。对比 Vortex 与 Ventus 的点积时，我们还发现，**两个 GPU 可能算出完全相同的错误结果**。

## 四款开源 GPU 的精度对照

把 `[2²⁵, 1, 1, −2²⁵]` 与四个 1 做点积，精确结果为 **2**，Vortex 和 Ventus 却都返回 **0**。交换最后两项，Ventus 得到 **2**，Vortex 仍然得到 **0**。这些输入都能用 TF32 和 FP32 精确表示。

![两种输入顺序下的点积结果、12 种排列中得到精确值的数量、四项和八项点积的差异比例，以及精确和为零时的输出分布。](experiments/gpu_alignment/figures/alignment.png)

[**组图 PDF**](experiments/gpu_alignment/figures/alignment.pdf) · [原始 132 组](experiments/gpu_alignment/results/permutations.csv) · [新增 48 组](experiments/gpu_alignment/results/extended.csv) · [RTL 与测试台](experiments/gpu_alignment/README.md)

**为什么换序会改变结果？** Ventus 先把第 0、2 项和第 1、3 项分别相加。交换后，两个大数在一路抵消，另一路保留了 1 + 1。Vortex 先把所有项对齐到最大的指数，再求和。将对齐窗口从 24 位加宽到 29 位，能在 *p* = 29 时保住两个 1。到了 *p* = 30，两项又都丢失了。

<details>
<summary><b>Vortex 与 Ventus 的输入范围和 CPU 对照</b></summary>

我们用同一份测试程序驱动 Vortex 的 TFR 点积电路和从 Ventus FPUv2 的 Chisel 源码生成的 RTL。Vortex 的乘数用 TF32，Ventus 用 FP32。每个输入都能用两种格式精确表示，所以这里的差异出现在计算过程中。

取每项 `aᵢ ∈ {−2²⁴, −1, 0, 1, 2²⁴}`、`bᵢ = 1`、`C = 0`，枚举所有排列组合。参考值先用整数精确求和，再按最近偶数舍入到 FP32。四项对应 Ventus 的 8 线程配置，八项对应默认的 32 线程配置。

| 点积长度 | 输入数 | 两边输出逐位相同 | 两边输出不同 | Vortex 与参考值相同 | Ventus 与参考值相同 |
|---|---:|---:|---:|---:|---:|
| [4 项](experiments/gpu_alignment/results/dot4.csv) | 625 | 537 | **88** | 625 | 537 |
| [8 项](experiments/gpu_alignment/results/dot8.csv.gz) | 390,625 | 267,849 | **122,776** | 390,625 | 267,849 |

在这两个有限输入集上，Ventus 的输出全部符合逐级 FP32 舍入的归约树模型。两种算法各有能保留小量的输入，下面两例的精确结果都为 **2**。

- **`[2²⁴, 1, 1, −2²⁴]`**。Vortex 得到 **2**。Ventus 先把第 0 和第 2 项相加，2²⁴ + 1 舍入到 2²⁴。另两项相加得到 −2²⁴ + 1，最终只剩 **1**。
- **`[2²⁵, 1, −2²⁵, 1]`**。Ventus 先让两个大数抵消，另一路保留 1 + 1，得到 **2**。Vortex 使用 24 位对齐窗口时，两个 1 都移出了窗口，结果为 **0**。

在下方软件实验图 F 的 [132 组排列](experiments/gpu_alignment/results/permutations.csv)上（*p* = 19–29），默认配置的两个电路有 104 组输出相同，其中 40 组都返回了 0。在 Vortex 的 `46238f4` 版本中，只把 `VX_CFG_TCU_ALIGN_BITS_TF32` 从 24 改到 29，得到精确值的次数就从 **72 次增加到 132 次**。Ventus 为 **84 次**。位宽 29 刚好覆盖这次扫描的最大指数差。新增的 [48 组排列](experiments/gpu_alignment/results/extended.csv)（*p* = 30–33）只比较 RTL，单独统计。这里没有评估面积、功耗或时序代价。

换成[图 F 的 arm64 CPU 记录](experiments/precision_gallery/data/dot.csv)作比较基准，结论会变。Ventus 的 132 个结果都与该次 PyTorch 输出逐位一致。Vortex 扩宽窗口后，与精确值相符的次数增加了，与 CPU 输出相符的次数却从 104 降至 84。

</details>

<details>
<summary><b>Nyuzi 的 RTL 与 C 模拟器对照</b></summary>

我们比较 Nyuzi 同一提交里的 `OP_RECIPROCAL` RTL 和 C 模拟器指令实现。输入 `0x7f400000` 时，模拟器返回有限次正规数 `0x002a0000`，RTL 却返回 NaN（`0x7faa0000`）。在偏置指数为 254 且查表地址非零时，8 位指数运算中的 253 − 254 回绕为 255。

完整遍历正 FP32 输入中偏置指数为 252、253、254 的 **25,165,824** 个值。第一段完全一致，第二段有 8,257,536 个值不同，第三段全部不同。仅第三段，RTL 就返回了 **8,126,464 个 NaN、131,072 个零和 131,072 个正无穷**。这个指令只给出近似倒数，比较依据是同一项目的两份实现。

以上都是模块级仿真。结论限定于固定版本、配置和输入集，未覆盖整机、实体芯片或所有浮点输入。[实验说明与后续候选](experiments/gpu_alignment/README.md) · [原始分区记录](experiments/gpu_alignment/results/nyuzi.csv) · [统计](experiments/gpu_alignment/results/summary.json) · [组图 PDF](experiments/gpu_alignment/figures/rtl-comparison.pdf)

![A 图给出各指数下 12 种排列中保留精确值 2 的数量。B 图按尾数查表地址显示 Nyuzi 倒数估算的 RTL 与模拟器差异。](experiments/gpu_alignment/figures/rtl-comparison.png)

</details>

## OpenGPU 倒数估算

[RISC-V V 规范](https://github.com/riscv/riscv-isa-manual/blob/25d24b1fc683597bc58e384b61510392e8712a3d/src/unpriv/vector-common.adoc#L3638-L3664)给出了一个可以直接复现的 `vfrec7.v` 用例。输入 `0x7f765432` 时，规定的 FP32 估算值是有限次正规数 **`0x00214000`**。[OpenGPU 的原始电路](https://github.com/OpenGPGPU/OpenGPU/blob/813b10ab49bbad81d2dabdf5b41b5ed217a17a34/src/main/scala/opengpu/core/execute/fpu/Fp32EstimateLane.scala#L75-L118)却返回 **`0x7f850000`（NaN）**，五个浮点异常标志全为零。这里按指令规范规定的七位估算结果逐位比较。

![OpenGPU 倒数估算的两个失效区间。左图中电路提前溢出，右图中次正规结果被错误编码。本地修复版在两段都与 RISC-V 规范一致。](experiments/opengpu_estimates/figures/vfrec7.png)

**图 A** 中，原电路提前一个指数档判断溢出。**图 B** 中，原电路在生成次正规结果时遗漏了隐含的前导位，指数为 −1 时还会回绕为 255。[本地 Chisel 补丁](experiments/opengpu_estimates/vfrec7.patch)分别修正了溢出判断和移位逻辑。

Z3 证明，计入正负两种符号，五种舍入模式下各有 **37,748,736 个 FP32 输入编码**会产生错误结果。出错集合在五种模式下相同。图中只画了正数一侧，下表统计两种符号。

| 输入绝对值范围 | 结果错误 | 异常标志错误 | 修复后仍有差异 |
|---|---:|---:|---:|
| [2⁻¹²⁸, 2⁻¹²⁷) | 4,194,304 | 4,194,304 | 0 |
| [2¹²⁶, 2¹²⁸) | 33,554,432 | 0 | 0 |

在单个运算通道无停顿、请求被接收后一个时钟沿返回结果的条件下，修复版对**全部 2³² 个输入编码**的结果和异常标志都与参考模型一致。作为对照，同一通道的倒数平方根指令 `vfrsqrt7.v` 在原版就通过了验证。另用 Spike 的 FP32 指令函数交叉核对了 [67,108,864 次扫描和 440 个定向测试](experiments/opengpu_estimates/results/spike.txt)，均与参考模型一致。

[**组图 PDF**](experiments/opengpu_estimates/figures/vfrec7.pdf) · [仿真数据](experiments/opengpu_estimates/results/) · [Z3 查询](experiments/opengpu_estimates/properties.smt2) · [证明结果](experiments/opengpu_estimates/results/proof.txt) · [复现说明](experiments/opengpu_estimates/README.md#reproduce)

## Vortex 倒数电路

[Vortex 的可选倒数电路](https://github.com/vortexgpgpu/vortex/blob/127178d6375c3cb525e2c8af0c77b5f2d52ed93e/hw/rtl/rtu/VX_rtu_recip.sv)在启用 `DSP_SEED` 时，对 **2¹²⁷ 返回零**，对**所有更大的正有限 FP32 输入返回 NaN**。我们修复了指数回绕，并将微小的倒数直接舍入到次正规数范围。

> **已验证的误差界** · 修复后，全部 **4,261,412,864** 个 FP32 正规输入都得到有限非零结果。最大相对误差为 **2104243 / 2⁴³ ≈ 2.39225 × 10⁻⁷**，在输入 `0x7f7fe976` 时达到。

[**RTL 补丁**](experiments/vortex_reciprocal/VX_rtu_recip-subnormal-fix.patch) · [证明脚本](experiments/vortex_reciprocal/scripts/) · [3,072 个分区的精确界](experiments/vortex_reciprocal/results/certified-bounds.csv) · [用 Z3 复验](#快速复验)

<details>
<summary><b>四组输入在修复前后的输出</b></summary>

| FP32 输入 | [原始 RTL](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv) | [修复后 RTL](experiments/vortex_reciprocal/source/fixed/VX_rtu_recip.sv) |
|---|---|---|
| `0x7ec00000` | `0x002aaaab` · 误差约 50% | `0x00555555` · 误差 2⁻²⁴ |
| `0x7f000000` | `0x00000000` · 零 | `0x00400000` · 精确 |
| `0x7f400000` | `0x7faaaaab` · NaN | `0x002aaaab` · 误差 2⁻²³ |
| `0x7f7fe976` | `0x7f800b46` · NaN | `0x002002d2` · 最大误差 |

[测试向量](experiments/vortex_reciprocal/results/probes/directed.json) · [逐例 Z3 查询](experiments/vortex_reciprocal/results/edge-proofs/)

</details>

<details>
<summary><b>RTL 验证覆盖了什么</b></summary>

[原始 RTL 注释](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv#L22)给出的光线追踪单元相对误差容差为 10⁻⁴。单独检查倒数电路，在 [2¹²⁶, 2¹²⁷) 的 8,388,608 个正 FP32 输入中，修复前有 **8,387,769** 个超过容差，修复后为 **0** 个。计数来自前 8,192 个连续输入的 Icarus 仿真和其余分区的 [Verilator 穷举极值](experiments/vortex_reciprocal/variants/original/results/native-e253-partitions.tsv)。

相对误差取 |*xy* − 1|，其中 *x* 为输入，*y* 为电路输出。我们用 Yosys 和 slang 提取状态转移关系，展开五个时钟沿。对偏置指数 127、253、254 穷举全部尾数，再用 Z3 验证指数缩放和符号对称性，从而覆盖其他有限正规输入。[3,072 个分区的精确界](experiments/vortex_reciprocal/results/certified-bounds.csv)与[各区间的最坏误差图](experiments/vortex_reciprocal/figures/reciprocal-before-after-en.png)均可查看。

验证限定在指定版本的 `VX_rtu_recip`，流水线检查固定 `enable=1` 和 `mask=1`。零和次正规**输入**保留原有的 `+FLT_MAX` 策略，不计入误差界。结果依赖 HDL 转换、Z3 和枚举脚本，不覆盖任意停顿、复位序列或整张 GPU。

</details>

## 七张图看浮点误差

A–D 展示 Vortex 倒数电路的缺陷、修复和剩余误差。E–G 来自独立的 PyTorch 和 NumPy 实验，展示舍入如何影响梯度、点积和停止条件。

![A–D 展示倒数电路的失效区间、容差、指数位和舍入偏差。E–G 展示梯度归零、点积相消和共轭梯度法提前停止。](experiments/precision_gallery/figures/overview.png)

[**组图 PDF**](experiments/precision_gallery/figures/overview.pdf) · [单图与数据](experiments/precision_gallery/) · [复现组图](experiments/precision_gallery/README.md#reproduce-the-figures)

<details>
<summary><b>A–G · 原图、关键观察及对应证据</b></summary>

| 原图 | 关键观察 | 数据与代码 |
|---|---|---|
| [A · 倒数输出](experiments/vortex_reciprocal/figures/reciprocal-output.png) | 橙色曲线到零为止。再大的正有限输入产生 NaN，图中单独标出。 | [Verilator 计数](experiments/vortex_reciprocal/variants/original/results/native-e254-partitions.tsv) |
| [B · 误差越界](experiments/vortex_reciprocal/figures/reciprocal-tolerance.png) | 从 2¹²⁶ 向上走 839 个 FP32 步长，到 `0x7e800347` 时首次超过 10⁻⁴。 | [边界检查](experiments/vortex_reciprocal/scripts/reciprocal_failure.py) |
| [C · 位模式](experiments/precision_gallery/figures/fp32-map.png) | 采样图中只有最上面两行发生变化。Z3 另行证明了偏置指数 1–252 的所有输出逐位不变。 | [Z3 查询](experiments/vortex_reciprocal/results/semantic/normal-path-bit-preservation.smt2) |
| [D · 舍入偏差](experiments/precision_gallery/figures/ulp-distance.png) | 图中三组正输入共 25,165,824 个，修复后有 75,587 个输出与正确舍入值相差一个 FP32 步长，没有更大的偏差。 | [完整分布](experiments/vortex_reciprocal/results/summary.json) |
| [E · 交叉熵](experiments/precision_gallery/figures/gradient.png) | 在这次 CPU 扫描中，目标梯度首次归零的间隔为 16.64。二分类 `log1p` 改写保留了小梯度。 | [901 个采样点](experiments/precision_gallery/data/gradient.csv) |
| [F · 点积相消](experiments/precision_gallery/figures/cancellation.png) | 当 *p* = 25 时，四个数的 12 种排列中有 8 种返回 0，4 种返回精确值 2。 | [132 组输入](experiments/precision_gallery/data/dot.csv) |
| [G · 假收敛](experiments/precision_gallery/figures/cg-residual.png) | FP32 共轭梯度法在第 232 步停止。用 FP64 代回原方程，残差仍是目标的 774 倍。 | [NumPy 代码](experiments/precision_gallery/gallery.py) |

</details>

## 快速复验

用 Python 3.9 及以上版本的标准库就能核对已保存的 RTL 输出，无需 GPU。

```bash
git clone https://github.com/HaibinLai/Z3-hardware.git
cd Z3-hardware
python3 experiments/gpu_alignment/alignment.py
python3 experiments/opengpu_estimates/check.py
```

两个脚本会重算参考值，核对保存的输出。完整构建和复验步骤见 [Vortex、Ventus 与 Nyuzi 仿真](experiments/gpu_alignment/README.md#reproduce)及 [OpenGPU 的 Spike 和 Z3 验证](experiments/opengpu_estimates/README.md#reproduce)。

<details>
<summary><b>用 Z3 重放反例并复验最坏误差分区</b></summary>

在 Linux 或 macOS 上，从仓库根目录执行以下命令。先重放输入 `0x7f400000` 的反例，再检查包含最坏输入的 8,192 个位模式。

```bash
cd experiments/vortex_reciprocal
python3 -m venv .venv
.venv/bin/python -m pip install z3-solver==4.15.4.0

# 分别检查原始版与修复版的记录输出是否可达、是否存在其他输出
for version in original fixed; do
  .venv/bin/z3 "results/edge-proofs/${version}-7f400000-attainable.smt2"
  .venv/bin/z3 "results/edge-proofs/${version}-7f400000-mismatch.smt2"
done

.venv/bin/python scripts/quickcheck.py
.venv/bin/python scripts/bounds.py --exponent 254 --index 1023
```

两版电路都应先输出 `sat`，再输出 `unsat`。这表示在查询指定的条件下，记录的输出可达且唯一。输入 `0x7f400000` 时，原版返回 `0x7faaaaab`（NaN），修复版返回 `0x002aaaab`。最后一条命令应报告 `max_input = 7f7fe976`，最大相对误差为 `2104243/8796093022208`。

快速检查会更新本地结果文件中的计时信息。[完整实验说明](experiments/vortex_reciprocal/README.md)包含全部分区的验证步骤。[组图复现说明](experiments/precision_gallery/README.md#reproduce-the-figures)列出了绘图依赖。

</details>

<details>
<summary><b>其他实验 · PyTorch、Vortex 和 Ventus</b></summary>

仓库根目录的实验对照 PyTorch CPU/CUDA 的浮点结果、Z3 的局部数值界，以及开源 GPU 的数值运算源码。原始实验在 Ubuntu 24.04、Python 3.12 的 `eightsocket` 节点完成。源码提交和软件版本记录在 `results/environment.json`。根目录实验通过 `setup_sources.sh` 获取第三方 GPU 源码。倒数实验另附所需的 RTL 快照。

1. **PyTorch CPU 交叉熵梯度反例。** 在 PyTorch `2.15.0+cpu` 中，输入 logits `[0,-18]`、目标类别 0、FP32 时，`F.cross_entropy` 的损失与目标梯度均为 0，另一类别梯度为 `1.5229979055675358e-8`。使用二分类恒等式 `log1p(exp(z1-z0))` 后，损失为 `1.5229979055675358e-8`，两维梯度分别为其负值和正值。详见 [`pytorch_precision.json`](results/pytorch_precision.json)。90 位 Decimal 参考是高精度数值近似，并非超越函数的严格误差证书。

2. **有限域上的符号证明。** 把指数和归约后的正小量抽象成 FP32 的 `s∈[2^-30,2^-24]`，舍入模式 RNE。Z3 证明 `fl(1+s)=1`，标准形式 `fl(fl(1/fl(1+s))-1)=0`，而改写的 `fl(-s/fl(1+s))<0`。真实数学目标梯度是 `-s/(1+s)`，因此标准形式的带符号误差恰为 `s/(1+s)`。用 FP32 位模式的整数量纲证明 `1/(2^30+1) ≤ error ≤ 1/(2^24+1)`，两个端点均可达到。SMT-LIB 查询在 `results/*.smt2`，结论在 [`proofs.json`](results/proofs.json)。此证明把 `s` 当作输入，不证明 PyTorch 的 `exp/log` 或整段 C++ 内核。

3. **Vortex 对齐模块的局部性质。** 对提交 `127178d6375c3cb525e2c8af0c77b5f2d52ed93e` 中未修改的 `VX_tcu_tfr_align.sv`、`VX_lzc.sv` 等模块，配置 `N=5, WI=25, WO=30, TCU_EXP_BITS=10`。Z3 对手工转写的 `sticky_bits` 表达式证明：它当且仅当启用 lane 的非零位在对齐右移中被丢弃时置 1。原始模块用轻量包与宏桩编译，在 Icarus 12 和 Verilator 5.020 上各通过 10,000 个输入向量、每个 5 lane 的 `sticky`、输出和符号检查。日志在 [`vortex_iverilog.log`](results/vortex_iverilog.log) 与 [`vortex_verilator.log`](results/vortex_verilator.log)。这验证的是模块级组合逻辑，未证明整个 GPU/FPU 或真实芯片。

4. **Ventus 源码结构模型与 PyTorch 对比。** Ventus 提交 `681172541a8a34ffb43c483a19c075acbc11a4eb` 固定的 `fpuv2` 子模块为 `7ea30df00f9353f2e8645b32665b13f9b3f69e6d`。`Tensor.scala` 的 `TCDotProduct(4)` 明确先做四个乘法，再配对 `(0,2)`、`(1,3)`，再相加和加 `C`。假设每个乘加级按 IEEE FP32 RNE 输出，输入 `a=[2^24,1,1,-2^24], b=[1,1,1,1], C=0` 的模型结果为 **1**，精确整数结果为 **2**。本机 PyTorch `torch.dot` 为 **1**，同形状 `torch.matmul` 为 **0**。Z3 核对了[该输入的模型结果](results/ventus_tree_case.json)。上面的[独立 RTL 仿真](experiments/gpu_alignment/README.md)复现了输出 1。

5. **625 个输入的完整枚举。** 取每个 `a_i∈{-2^24,-1,0,1,2^24}`、`b_i=1`，Ventus 结构模型和本机 `torch.dot` 的误差范围均为 `[-2,2]`，本机 `torch.matmul` 为 `[-3,3]`。两种 PyTorch API 在 88 个输入上结果不同。这个范围只针对明确列出的 625 个输入以及本机 PyTorch CPU 构建，不外推到所有 FP32 输入或 Ventus RTL。详见 [`exhaustive_small_domain.json`](results/exhaustive_small_domain.json)。

### 验证范围

- Ventus 已生成包含 `TCMulPipe` 和 `TCAddPipe` 的点积 RTL，逐位检查了最终输出。各级内部结果、异常标志和任意停顿仍待验证。
- 需要将具体 PyTorch 算子后端的归约次序固定并建模，才能把它的误差界作为软件实现的形式化结论。当前 PyTorch 结果是实测和有限输入枚举。
- 已在单张 V100 上运行 PyTorch CUDA。尚未得到 Vortex 与 Ventus 整机的端到端精度界。

### V100 上的 PyTorch CUDA 对照

使用一张 Tesla V100（计算能力 7.0）、PyTorch `2.14.1+cu126`，其二进制构建包含 `sm_70`。设置 `CUDA_VISIBLE_DEVICES=0` 后，FP32 logits `[0,-18]` 的标准交叉熵梯度为 `[0,1.5229980832032197e-8]`，改写形式为 `[-1.5229980832032197e-8,1.5229980832032197e-8]`。同一组四项点积见证在 CUDA `torch.dot` 为 1、`torch.matmul` 为 0。625 个有限域输入的 CUDA 误差范围仍分别为 `[-2,2]` 和 `[-3,3]`，两 API 在 88 个输入上结果不同。详见 [`pytorch_cuda_precision.json`](results/pytorch_cuda_precision.json)。这些是 CUDA 软件栈在 V100 上的实测值，不是 Vortex 或 Ventus 的 RTL 输出。

### 同一 PyTorch 版本的 CPU/GPU 对照

在同一个 `2.14.1+cu126` 构建中，FP32 logits `[0,-18]` 的标准交叉熵目标梯度在 CPU 与 V100 都为 0，另一类梯度分别是 `1.5229979055675358e-8` 和 `1.5229980832032197e-8`，差 `1.7763568394002505e-15`（该量级的一个 FP32 ULP）。同版本的 625 个点积输入上，CPU 与 CUDA 的 `dot` 相互一致，`matmul` 也相互一致。`dot` 与 `matmul` 之间的 88 个差异仍然存在。详见 [`pytorch_cpu_cuda_matched.json`](results/pytorch_cpu_cuda_matched.json)。此对照固定了 PyTorch 版本，但不固定 CPU 与 CUDA 的底层 `exp` 实现。

</details>

<details>
<summary><b>根目录实验的安装与重跑</b></summary>

从仓库根目录执行。以下命令适用于 Ubuntu 24.04、Python 3.12。先安装 Git、C++ 编译器、Icarus Verilog 12 和 Verilator 5.020，并下载固定版本的 GPU 源码：

```bash
./setup_sources.sh
python3 -m venv .venv
.venv/bin/python -m pip install z3-solver==5.3.3 numpy==2.5.4
.venv/bin/python -m pip install 'torch==2.15.0+cpu' --index-url https://download.pytorch.org/whl/cpu
./run_all.sh
```

`run_all.sh` 运行 PyTorch CPU、Z3、Ventus 源码结构模型和 Vortex RTL 仿真。若仿真器不在 `PATH`，可以分别设置 `IVERILOG_BIN`、`VVP_BIN`、`VERILATOR_BIN`。Icarus 的支持文件在非标准目录时设置 `IVERILOG_BASE`。在原始节点上，脚本还会自动识别 `vendor/apt` 下的本地仿真器。

V100 或其他受对应 PyTorch wheel 支持的 CUDA 设备可以运行：

```bash
python3 -m venv .venv-cuda
.venv-cuda/bin/python -m pip install 'torch==2.14.1+cu126' --index-url https://download.pytorch.org/whl/cu126
.venv-cuda/bin/python -m pip install numpy==2.5.4
./run_cuda.sh
```

CPU 和 CUDA 虚拟环境的完整包版本分别在 `requirements-lock.txt` 和 `requirements-cuda-lock.txt`。`rtl_test/tb_tfr_align.sv` 一次赋值完整打包输入总线。开发时逐项驱动打包数组导致 Verilator 5.020 的测试台出现假失败。静态向量和整条总线赋值后，两种仿真器均通过。这次假失败只涉及对齐模块的测试台。

</details>

[English](README.md) · [第三方许可](THIRD_PARTY_NOTICES.md)
