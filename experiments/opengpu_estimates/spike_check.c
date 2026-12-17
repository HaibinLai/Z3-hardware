// Independently replay every transaction using the FP32 helpers called by Spike.
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "softfloat.h"

static unsigned long check_trace(const char *path) {
    FILE *file = fopen(path, "r");
    char line[256], op[16];
    if (!file || !fgets(line, sizeof line, file)) exit(1);
    unsigned long n = 0;
    while (fgets(line, sizeof line, file)) {
        unsigned rm, lo, hi, y, flags;
        if (sscanf(line, "%15[^,],%u,%x,%x,%*x,%*x,%*x,%*x,%x,%x",
                   op, &rm, &lo, &hi, &y, &flags) != 6 || hi < lo) exit(1);
        const bool rec = strcmp(op, "vfrec7") == 0;
        if (!rec && strcmp(op, "vfrsqrt7") != 0) exit(1);
        softfloat_roundingMode = rm;
        for (uint32_t x = lo;; x++) {
            softfloat_exceptionFlags = 0;
            float32_t a = { .v = x };
            float32_t b = rec ? f32_recip7(a) : f32_rsqrte7(a);
            if (b.v != y || softfloat_exceptionFlags != flags) {
                fprintf(stderr, "%s x=%08x rm=%u, Spike %08x/%02x, ISA %08x/%02x\n",
                        op, x, rm, b.v, (unsigned)softfloat_exceptionFlags, y, flags);
                exit(1);
            }
            n++;
            if (x == hi) break;
        }
    }
    fclose(file);
    return n;
}

int main(void) {
    unsigned long sweep = check_trace("ranges.csv"), probes = check_trace("probes.csv");
    if (sweep != 67108864 || probes != 440) return 1;
    printf("Spike matches ISA result and fflags on %lu sweep and %lu directed transactions.\n",
           sweep, probes);
    return 0;
}
