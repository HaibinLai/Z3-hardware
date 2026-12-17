// Call the upstream static opcode handler in its original translation unit.
#include "processor.c"

int main(void) {
    if (scalar_arithmetic_op(OP_RECIPROCAL, 0, 0x3f800000u) != 0x3f800000u ||
        scalar_arithmetic_op(OP_RECIPROCAL, 0, 0x7f000000u) != 0x00400000u) {
        fprintf(stderr, "Need FP32 division with gradual underflow\n");
        return 1;
    }
    for (uint32_t base = 0x7e000000u; base < 0x7f800000u; base += 1u << 17) {
        uint32_t first = scalar_arithmetic_op(OP_RECIPROCAL, 0, base);
        for (uint32_t x = base + 1; x < base + (1u << 17); x++) {
            if (scalar_arithmetic_op(OP_RECIPROCAL, 0, x) != first)
                return 1;
        }
        printf("EMU %08" PRIx32 " %08" PRIx32 "\n", base, first);
    }
    return 0;
}
