// Stream one transaction per edge. Emit a range only after observing every
// result in it, splitting whenever the value or flags of any path change.
#include "Vmiter.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>

struct Sample {
    uint32_t dut, fix, ref;
    unsigned dut_flags, fix_flags, ref_flags;
    bool operator==(const Sample& s) const {
        return dut == s.dut && fix == s.fix && ref == s.ref &&
               dut_flags == s.dut_flags && fix_flags == s.fix_flags && ref_flags == s.ref_flags;
    }
};

static Sample tick(Vmiter& top, uint32_t x) {
    top.x = x;
    top.clock = 0;
    top.eval();
    if (!top.ready) std::abort();
    top.clock = 1;
    top.eval();
    if (!top.valid) std::abort();
    return {top.original, top.repaired, top.expected,
            top.original_flags, top.repaired_flags, top.expected_flags};
}

static void emit(FILE* file, const Vmiter& top, uint32_t lo, uint32_t hi, const Sample& s) {
    std::fprintf(file, "%s,%u,%08x,%08x,%08x,%02x,%08x,%02x,%08x,%02x\n",
        top.rsqrt ? "vfrsqrt7" : "vfrec7", top.rm, lo, hi,
        s.dut, s.dut_flags, s.fix, s.fix_flags, s.ref, s.ref_flags);
}

static void sweep(Vmiter& top, FILE* file, uint32_t begin, uint32_t end) {
    uint32_t first = begin;
    Sample prev = tick(top, begin);
    for (uint32_t x = begin + 1; x < end; ++x) {
        Sample now = tick(top, x);
        if (!(now == prev)) {
            emit(file, top, first, x - 1, prev);
            first = x;
            prev = now;
        }
    }
    emit(file, top, first, end - 1, prev);
}

int main() {
    Vmiter top;
    FILE* ranges = std::fopen("ranges.csv", "w");
    FILE* probes = std::fopen("probes.csv", "w");
    if (!ranges || !probes) return 1;
    for (auto file : {ranges, probes})
        std::fputs("op,rm,first,last,original,original_flags,repaired,repaired_flags,isa,isa_flags\n", file);
    for (unsigned op = 0; op < 2; ++op) {
        top.rsqrt = op;
        top.rm = 0;
        sweep(top, ranges, 0, 0x00800000);
        for (unsigned e = 252; e <= 254; ++e)
            sweep(top, ranges, e << 23, (e + 1) << 23);

        for (unsigned rm = 0; rm < 5; ++rm) {
            top.rm = rm;
            for (uint32_t sign : {0u, 0x80000000u})
                for (uint32_t mag : {
                         0u, 1u, 0x001fffffu, 0x00200000u, 0x003fffffu, 0x00400000u,
                         0x00718abcu, 0x007fffffu, 0x00800000u, 0x3f800000u, 0x40000000u,
                         0x7e7fffffu, 0x7e800000u, 0x7ec00000u, 0x7effffffu, 0x7f000000u,
                         0x7f400000u, 0x7f765432u, 0x7f7fffffu, 0x7f800000u, 0x7f800001u,
                         0x7fc00000u}) {
                    const uint32_t x = sign | mag;
                    emit(probes, top, x, x, tick(top, x));
                }
        }
    }
    top.final();
    return std::fclose(ranges) || std::fclose(probes);
}
