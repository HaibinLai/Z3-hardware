#!/usr/bin/env bash
# Rebuild in a disposable directory. Leave user checkouts and recorded data alone.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
work=$PWD
cp "$src/../../setup_sources.sh" .
bash setup_sources.sh
git -C vortex sparse-checkout add ci
git -C fpuv2 submodule update --init --depth 1 fudian

# Check the upstream Ventus dependency as well as the repository's earlier pin.
ventus_dec=728e92a421ddbcb283dc8246f7b4be3dcb6609a5
git -C ventus fetch -q --depth=1 origin "$ventus_dec"
for rev in HEAD "$ventus_dec"; do
    test "$(git -C ventus rev-parse "$rev:dependencies/fpuv2")" = "$(git -C fpuv2 rev-parse HEAD)"
done
test "$(git -C fpuv2/fudian rev-parse HEAD)" = e1bd4695ca7beb36a5ce7357e9527ad9e95b9ec1

# Fetch only the directories used by the two additional snapshots.
sparse_pin() {
    local dest=$1 url=$2 rev=$3
    shift 3
    git init -q "$dest"
    git -C "$dest" remote add origin "$url"
    git -C "$dest" sparse-checkout init --cone
    git -C "$dest" sparse-checkout set "$@"
    git -C "$dest" fetch -q --filter=blob:none --depth=1 origin "$rev"
    git -C "$dest" checkout -q --detach FETCH_HEAD
    test "$(git -C "$dest" rev-parse HEAD)" = "$rev"
}
sparse_pin vx_dec https://github.com/vortexgpgpu/vortex.git \
    46238f47524bae3b4c08a38790d15ac23cea3d1c ci hw/rtl/libs hw/rtl/tcu hw/rtl/fpu
sparse_pin nyuzi https://github.com/jbush001/NyuziProcessor.git \
    55b7220ab456e75359ac0184128920410b11ed3e hardware/core tools/emulator

cp "$src/Emit.scala" fpuv2/src/main/scala/
(cd fpuv2 && bash mill --no-server 'fpuv2[chisel].runMain' Emit "$work")
verilator --version
compile_tb() {
    local dest=$1
    shift
    if ! verilator --binary --timing -j 4 --top-module tb --Mdir "$dest" "$@" >"$dest.log" 2>&1; then
        cat "$dest.log" >&2
        exit 1
    fi
}
for tree in vortex vx_dec; do
    rtl="$tree/hw/rtl"
    gen="$tree/ci/gen_config.py"
    XLEN=32 python3 "$gen" --config "$tree/VX_config.toml" --output VX_config.vh --format verilog
    XLEN=32 python3 "$gen" --config "$tree/VX_types.toml" --output VX_types.vh --format verilog --resolved
    for n in 4 8; do
        flags=(-DVX_CFG_XLEN=32 -DVX_CFG_EXT_TCU_ENABLE -DVX_CFG_TCU_TF32_ENABLE
               -DVX_CFG_TCU_TYPE_TFR -DVX_CFG_TCU_LATENCY=4 -DVX_CFG_NUM_THREADS=$((n*n))
               -I. -I"$rtl" -I"$rtl/tcu" -I"$rtl/tcu/tfr" -I"$rtl/libs" -I"$rtl/fpu"
               "$rtl/VX_gpu_pkg.sv" "$rtl/tcu/VX_tcu_pkg.sv" "ventus$n.sv" "$src/tb_dot.sv")
        if [ "$n" = 8 ]; then flags+=(-DEIGHT); fi
        compile_tb "$tree$n" "${flags[@]}"
        if [ "$tree$n" = vx_dec4 ]; then
            compile_tb wide -DVX_CFG_TCU_ALIGN_BITS_TF32=29 "${flags[@]}"
        fi
    done
done

rtl=nyuzi/hardware/core
compile_tb nyuzi_obj -I"$rtl" "$rtl/int_execute_stage.sv" "$src/tb_nyuzi.sv"
# The C harness only calls the scalar arithmetic handler. Discard unused UI and device code.
link=-Wl,--gc-sections
if [ "$(uname -s)" = Darwin ]; then link=-Wl,-dead_strip; fi
cc -std=gnu11 -O2 -ffunction-sections -fdata-sections "$link" -Inyuzi/tools/emulator \
    "$src/nyuzi_emu.c" -lm -o emu
python3 "$src/alignment.py" --simulate "$work"
