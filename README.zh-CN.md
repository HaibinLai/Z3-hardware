# Z3-hardware · GPU RTL 浮点精度验证

[English](README.md) · [RTL 补丁](experiments/vortex_reciprocal/VX_rtu_recip-subnormal-fix.patch) · [快速复验](#快速复验) · [七张原图与数据](experiments/precision_gallery/README.md) · [组图 PDF](experiments/precision_gallery/figures/overview.pdf)

我们在 [Vortex GPU](https://github.com/vortexgpgpu/vortex/blob/127178d6375c3cb525e2c8af0c77b5f2d52ed93e/hw/rtl/rtu/VX_rtu_recip.sv) 的可选倒数电路 `DSP_SEED` 中发现了一个错误。输入 2¹²⁷ 时，电路返回零。再往上，**全部 8,388,607 个更大的正有限 FP32 输入都返回 NaN**。

我们修复了 SystemVerilog 中的指数回绕和次正规输出打包逻辑，用 Z3 和完整的分区枚举验证了从 RTL 提取的模型。修复后，**全部 4,261,412,864 个有限正规 FP32 输入**都得到有限非零结果。相对误差 |*xy* − 1| 的最大值为 **2104243 / 2⁴³ ≈ 2.39225 × 10⁻⁷**，在输入 `0x7f7fe976`、输出 `0x002002d2` 时达到。

## 七张图看浮点误差

A–D 展示 Vortex 倒数电路的缺陷、修复和剩余误差。E–G 来自独立的 PyTorch 和 NumPy 实验，展示舍入如何影响梯度、点积和停止条件。

![A–D 展示倒数电路的失效区间、容差、指数位和舍入偏差。E–G 展示梯度归零、点积相消和共轭梯度法提前停止。](experiments/precision_gallery/figures/overview.png)

| 原图 | 关键观察 | 数据与代码 |
|---|---|---|
| [A · 倒数输出](experiments/vortex_reciprocal/figures/reciprocal-output.png) | 橙色曲线到零为止。再大的正有限输入产生 NaN，图中单独标出。 | [Verilator 计数](experiments/vortex_reciprocal/variants/original/results/native-e254-partitions.tsv) |
| [B · 误差越界](experiments/vortex_reciprocal/figures/reciprocal-tolerance.png) | 从 2¹²⁶ 向上走 839 个 FP32 步长，到 `0x7e800347` 时首次超过 10⁻⁴。 | [边界检查](experiments/vortex_reciprocal/scripts/reciprocal_failure.py) |
| [C · 位模式](experiments/precision_gallery/figures/fp32-map.png) | 采样图中只有最上面两行发生变化。Z3 另行证明了偏置指数 1–252 的所有输出逐位不变。 | [Z3 查询](experiments/vortex_reciprocal/results/semantic/normal-path-bit-preservation.smt2) |
| [D · 舍入偏差](experiments/precision_gallery/figures/ulp-distance.png) | 图中三组正输入共 25,165,824 个，修复后有 75,587 个输出与正确舍入值相差一个 FP32 步长，没有更大的偏差。 | [完整分布](experiments/vortex_reciprocal/results/summary.json) |
| [E · 交叉熵](experiments/precision_gallery/figures/gradient.png) | 在这次 CPU 扫描中，目标梯度首次归零的间隔为 16.64。二分类 `log1p` 改写保留了小梯度。 | [901 个采样点](experiments/precision_gallery/data/gradient.csv) |
| [F · 点积相消](experiments/precision_gallery/figures/cancellation.png) | 当 *p* = 25 时，四个数的 12 种排列中有 8 种返回 0，4 种返回精确值 2。 | [132 组输入](experiments/precision_gallery/data/dot.csv) |
| [G · 假收敛](experiments/precision_gallery/figures/cg-residual.png) | FP32 共轭梯度法在第 232 步停止。用 FP64 代回原方程，残差仍是目标的 774 倍。 | [NumPy 代码](experiments/precision_gallery/gallery.py) |

## RTL 验证覆盖了什么

[原始 RTL 注释](experiments/vortex_reciprocal/source/original/VX_rtu_recip.sv#L22)给出的光线追踪单元相对误差容差为 10⁻⁴。单独检查倒数电路，在 [2¹²⁶, 2¹²⁷) 的 8,388,608 个正 FP32 输入中，修复前有 **8,387,769** 个超过容差，修复后为 **0** 个。计数来自前 8,192 个连续输入的 Icarus 仿真和其余分区的 [Verilator 穷举极值](experiments/vortex_reciprocal/variants/original/results/native-e253-partitions.tsv)。

我们用 Yosys 和 slang 提取状态转移关系，展开五个时钟沿。对偏置指数 127、253、254 穷举全部尾数，再用指数缩放和符号对称性覆盖其他有限正规输入。[3,072 个分区的精确界](experiments/vortex_reciprocal/results/certified-bounds.csv)与[各区间的最坏误差图](experiments/vortex_reciprocal/figures/reciprocal-before-after-en.png)均可查看。

验证限定在指定版本的 `VX_rtu_recip`，流水线检查固定 `enable=1` 和 `mask=1`。零和次正规**输入**保留原有的 `+FLT_MAX` 策略，不计入误差界。结果依赖 HDL 转换、Z3 和枚举脚本，不覆盖任意停顿、复位序列或整张 GPU。

## 快速复验

在 Linux 或 macOS 上使用 Python 3 即可。先重放输入 `0x7f400000` 的反例，再检查包含最坏输入的 8,192 个位模式。

```bash
git clone https://github.com/HaibinLai/Z3-hardware.git
cd Z3-hardware/experiments/vortex_reciprocal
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

## 其他模型与实测结果

仓库根目录的实验对照 PyTorch CPU/CUDA 的浮点结果、Z3 的局部数值界，以及开源 GPU 的数值运算源码。原始实验在 Ubuntu 24.04、Python 3.12 的 `eightsocket` 节点完成；源码提交和软件版本记录在 `results/environment.json`。根目录实验通过 `setup_sources.sh` 获取第三方 GPU 源码。倒数实验另附所需的 RTL 快照。

1. **PyTorch CPU 交叉熵梯度反例。** 在 PyTorch `2.15.0+cpu` 中，输入 logits `[0,-18]`、目标类别 0、FP32 时，`F.cross_entropy` 的损失与目标梯度均为 0，另一类别梯度为 `1.5229979055675358e-8`。使用二分类恒等式 `log1p(exp(z1-z0))` 后，损失为 `1.5229979055675358e-8`，两维梯度分别为其负值和正值。详见 [`pytorch_precision.json`](results/pytorch_precision.json)。90 位 Decimal 参考是高精度数值近似，并非超越函数的严格误差证书。

2. **有限域上的符号证明。** 把指数和归约后的正小量抽象成 FP32 的 `s∈[2^-30,2^-24]`，舍入模式 RNE。Z3 证明 `fl(1+s)=1`，标准形式 `fl(fl(1/fl(1+s))-1)=0`，而改写的 `fl(-s/fl(1+s))<0`。真实数学目标梯度是 `-s/(1+s)`，因此标准形式的带符号误差恰为 `s/(1+s)`；用 FP32 位模式的整数量纲证明 `1/(2^30+1) ≤ error ≤ 1/(2^24+1)`，两个端点均可达到。SMT-LIB 查询在 `results/*.smt2`，结论在 [`proofs.json`](results/proofs.json)。此证明把 `s` 当作输入，不证明 PyTorch 的 `exp/log` 或整段 C++ 内核。

3. **Vortex 对齐模块的局部性质。** 对提交 `127178d6375c3cb525e2c8af0c77b5f2d52ed93e` 中未修改的 `VX_tcu_tfr_align.sv`、`VX_lzc.sv` 等模块，配置 `N=5, WI=25, WO=30, TCU_EXP_BITS=10`。Z3 对手工转写的 `sticky_bits` 表达式证明：它当且仅当启用 lane 的非零位在对齐右移中被丢弃时置 1。原始模块用轻量包与宏桩编译，在 Icarus 12 和 Verilator 5.020 上各通过 10,000 个输入向量、每个 5 lane 的 `sticky`、输出和符号检查。日志在 [`vortex_iverilog.log`](results/vortex_iverilog.log) 与 [`vortex_verilator.log`](results/vortex_verilator.log)。这验证的是模块级组合逻辑，未证明整个 GPU/FPU 或真实芯片。

4. **Ventus 源码结构模型与 PyTorch 对比。** Ventus 提交 `681172541a8a34ffb43c483a19c075acbc11a4eb` 固定的 `fpuv2` 子模块为 `7ea30df00f9353f2e8645b32665b13f9b3f69e6d`。`Tensor.scala` 的 `TCDotProduct(4)` 明确先做四个乘法，再配对 `(0,2)`、`(1,3)`，再相加和加 `C`。假设每个乘加级按 IEEE FP32 RNE 输出，输入 `a=[2^24,1,1,-2^24], b=[1,1,1,1], C=0` 的模型结果为 **1**，精确整数结果为 **2**；本机 PyTorch `torch.dot` 为 **1**，同形状 `torch.matmul` 为 **0**。Z3 核对了模型在该输入上的结果；尚未运行 Ventus 生成的 RTL。详见 [`ventus_tree_case.json`](results/ventus_tree_case.json)。

5. **625 个输入的完整枚举。** 取每个 `a_i∈{-2^24,-1,0,1,2^24}`、`b_i=1`，Ventus 结构模型和本机 `torch.dot` 的误差范围均为 `[-2,2]`，本机 `torch.matmul` 为 `[-3,3]`。两种 PyTorch API 在 88 个输入上结果不同。这个范围只针对明确列出的 625 个输入以及本机 PyTorch CPU 构建，不外推到所有 FP32 输入或 Ventus RTL。详见 [`exhaustive_small_domain.json`](results/exhaustive_small_domain.json)。

### 验证范围

- Ventus 的 `TCMulPipe`/`TCAddPipe` 仍需生成 Verilog，并用相同见证输入跑 RTL，核对每级舍入与异常行为；当前结果是源码结构模型。
- 需要将具体 PyTorch 算子后端的归约次序固定并建模，才能把它的误差界作为软件实现的形式化结论；当前 PyTorch 结果是实测和有限输入枚举。
- 已在单张 V100 上运行 PyTorch CUDA；尚未得到 Vortex 与 Ventus 整机的端到端精度界。

### V100 上的 PyTorch CUDA 对照

使用一张 Tesla V100（计算能力 7.0）、PyTorch `2.14.1+cu126`，其二进制构建包含 `sm_70`。设置 `CUDA_VISIBLE_DEVICES=0` 后，FP32 logits `[0,-18]` 的标准交叉熵梯度为 `[0,1.5229980832032197e-8]`，改写形式为 `[-1.5229980832032197e-8,1.5229980832032197e-8]`。同一组四项点积见证在 CUDA `torch.dot` 为 1、`torch.matmul` 为 0。625 个有限域输入的 CUDA 误差范围仍分别为 `[-2,2]` 和 `[-3,3]`，两 API 在 88 个输入上结果不同。详见 [`pytorch_cuda_precision.json`](results/pytorch_cuda_precision.json)。这些是 CUDA 软件栈在 V100 上的实测值，不是 Vortex 或 Ventus 的 RTL 输出。

### 同一 PyTorch 版本的 CPU/GPU 对照

在同一个 `2.14.1+cu126` 构建中，FP32 logits `[0,-18]` 的标准交叉熵目标梯度在 CPU 与 V100 都为 0，另一类梯度分别是 `1.5229979055675358e-8` 和 `1.5229980832032197e-8`，差 `1.7763568394002505e-15`（该量级的一个 FP32 ULP）。同版本的 625 个点积输入上，CPU 与 CUDA 的 `dot` 相互一致，`matmul` 也相互一致；`dot` 与 `matmul` 之间的 88 个差异仍然存在。详见 [`pytorch_cpu_cuda_matched.json`](results/pytorch_cpu_cuda_matched.json)。此对照固定了 PyTorch 版本，但不固定 CPU 与 CUDA 的底层 `exp` 实现。

<details>
<summary>根目录实验的安装与重跑（PyTorch、Vortex 对齐模块和 Ventus 模型）</summary>

从仓库根目录执行。以下命令适用于 Ubuntu 24.04、Python 3.12。先安装 Git、C++ 编译器、Icarus Verilog 12 和 Verilator 5.020，并下载固定版本的 GPU 源码：

```bash
./setup_sources.sh
python3 -m venv .venv
.venv/bin/python -m pip install z3-solver==5.3.3 numpy==2.5.4
.venv/bin/python -m pip install 'torch==2.15.0+cpu' --index-url https://download.pytorch.org/whl/cpu
./run_all.sh
```

`run_all.sh` 运行 PyTorch CPU、Z3、Ventus 源码结构模型和 Vortex RTL 仿真。若仿真器不在 `PATH`，可以分别设置 `IVERILOG_BIN`、`VVP_BIN`、`VERILATOR_BIN`；Icarus 的支持文件在非标准目录时设置 `IVERILOG_BASE`。在原始节点上，脚本还会自动识别 `vendor/apt` 下的本地仿真器。

V100 或其他受对应 PyTorch wheel 支持的 CUDA 设备可以运行：

```bash
python3 -m venv .venv-cuda
.venv-cuda/bin/python -m pip install 'torch==2.14.1+cu126' --index-url https://download.pytorch.org/whl/cu126
.venv-cuda/bin/python -m pip install numpy==2.5.4
./run_cuda.sh
```

CPU 和 CUDA 虚拟环境的完整包版本分别在 `requirements-lock.txt` 和 `requirements-cuda-lock.txt`。`rtl_test/tb_tfr_align.sv` 一次赋值完整打包输入总线。开发时逐项驱动打包数组导致 Verilator 5.020 的测试台出现假失败；静态向量和整条总线赋值后，两种仿真器均通过。这次假失败只涉及对齐模块的测试台。

</details>
