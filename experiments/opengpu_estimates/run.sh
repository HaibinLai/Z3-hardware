#!/usr/bin/env bash
# Build both variants from pinned sources in a new directory.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
if [ "${KEEP_BUILD:-0}" = 1 ]; then
    echo "Keeping build in $work"
else
    trap 'rm -rf "$work"' EXIT
fi
cd "$work"
mkdir -p project src/main/scala/opengpu/core/execute/fpu
gpu=https://raw.githubusercontent.com/OpenGPGPU/OpenGPU/813b10ab49bbad81d2dabdf5b41b5ed217a17a34
isa=https://raw.githubusercontent.com/riscv/riscv-isa-manual/25d24b1fc683597bc58e384b61510392e8712a3d
for name in vfrec7 vfrsqrt7; do
    curl -fsSL --retry 3 "$isa/src/unpriv/images/wavedrom/$name.edn" -o "$name.edn"
done
for name in Fp32Types Fp32EstimateLane; do
    curl -fsSL --retry 3 "$gpu/src/main/scala/opengpu/core/execute/fpu/$name.scala" -o "src/main/scala/opengpu/core/execute/fpu/$name.scala"
done
curl -fsSL --retry 3 https://repo.maven.apache.org/maven2/org/scala-sbt/sbt-launch/1.10.7/sbt-launch-1.10.7.jar -o sbt.jar
python3 - <<'PY'
from hashlib import sha256
from pathlib import Path
for path, digest in {
    "sbt.jar": "3cca02818047327a83efde776103a1ef92f76f72c062badbbb062499a3270c07",
    "src/main/scala/opengpu/core/execute/fpu/Fp32Types.scala": "ad8bc640ab4eaf2d8a9f22704bc19c328a04658d77e8ab601731dec096c660e3",
    "src/main/scala/opengpu/core/execute/fpu/Fp32EstimateLane.scala": "4e0811024f13ff47630123c7ec38b556eaacd769daaa53952edfd9c837418eb4",
}.items():
    if sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise SystemExit("Unexpected checksum for " + path)
PY
cp "$src/Emit.scala" src/main/scala/
echo 'sbt.version=1.10.7' >project/build.properties
cat >build.sbt <<'SBT'
scalaVersion := "2.13.18"
libraryDependencies += "org.chipsalliance" %% "chisel" % "7.15.0"
addCompilerPlugin("org.chipsalliance" % "chisel-plugin" % "7.15.0" cross CrossVersion.full)
Compile / scalacOptions ++= Seq("-language:reflectiveCalls", "-Ymacro-annotations")
SBT
cat >repositories <<'REPOS'
[repositories]
local
central: https://repo.maven.apache.org/maven2
REPOS
export COURSIER_REPOSITORIES=https://repo.maven.apache.org/maven2
emit() {
    java -Dsbt.override.build.repos=true -Dsbt.repository.config="$PWD/repositories" \
        -Dsbt.supershell=false -jar sbt.jar "runMain Emit $1.sv"
}
emit orig
patch -p1 <"$src/vfrec7.patch"
emit fixed
python3 "$src/prepare.py"
cp "$src/miter.sv" "$src/simulate.cpp" .
verilator --cc --exe --build -j 4 --top-module miter Original.sv Repaired.sv miter.sv simulate.cpp
obj_dir/Vmiter
for name in ranges.csv probes.csv; do cmp "$name" "$src/results/$name"; done

# Cross-check every recorded ISA value and exception mask with Spike's C helpers.
git init -q spike
git -C spike remote add origin https://github.com/riscv-software-src/riscv-isa-sim.git
git -C spike sparse-checkout init --cone
git -C spike sparse-checkout set softfloat
git -C spike fetch -q --filter=blob:none --depth=1 origin 129eaa195093de986dda812ba283f923f6883062
git -C spike checkout -q --detach FETCH_HEAD
git -C spike submodule update --init --depth 1 berkeley-softfloat-3
sf=spike/softfloat
: >config.h
cc -std=c11 -O2 -I. -I"$sf" -Ispike/berkeley-softfloat-3/source/include \
    "$src/spike_check.c" "$sf"/fall_reciprocal.c "$sf"/*_classify.c \
    spike/berkeley-softfloat-3/source/softfloat_state.c -o spike_check
./spike_check | tee spike.txt
cmp spike.txt "$src/results/spike.txt"

yosys_bin=${YOSYS_BIN:-yosys}
"$yosys_bin" -q -p 'read_verilog -sv Original.sv Repaired.sv miter.sv; prep -top miter -flatten; memory_map; opt; dffunmap; write_smt2 miter.smt2'
cat miter.smt2 "$src/properties.smt2" >combined.smt2
z3 combined.smt2 | tee proof.txt
cmp proof.txt "$src/results/proof.txt"
python3 "$src/check.py"
