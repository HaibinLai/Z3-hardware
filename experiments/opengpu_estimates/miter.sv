// One accepted unary operation per clock. Both lanes and the reference register
// their outputs on the same edge. Match the full encoding, including signed zero.
module miter(
    input wire clock, input wire [31:0] x, input wire [2:0] rm, input wire rsqrt,
    output wire [31:0] original, repaired, output wire [4:0] original_flags, repaired_flags,
    output reg [31:0] expected, output reg [4:0] expected_flags,
    output wire ready, valid
);
    wire r0, r1, v0, v1;
    assign ready = r0 && r1;
    assign valid = v0 && v1;

    // Fp32Types.scala assigns 15 and 16 to recip7 and rsqrt7.
    Original original_lane (
        .clock, .reset(1'b0), .io_in_valid(1'b1), .io_out_ready(1'b1),
        .io_in_bits_operandA(x), .io_in_bits_operandB('0), .io_in_bits_operandC('0),
        .io_in_bits_operation(rsqrt ? 5'd16 : 5'd15), .io_in_bits_roundingMode(rm),
        .io_in_bits_operationModifier(1'b0), .io_in_bits_exactFunction('0), .io_in_bits_tag('0),
        .io_in_ready(r0), .io_out_valid(v0), .io_out_bits_tag(),
        .io_out_bits_result(original), .io_out_bits_status(original_flags)
    );
    Repaired repaired_lane (
        .clock, .reset(1'b0), .io_in_valid(1'b1), .io_out_ready(1'b1),
        .io_in_bits_operandA(x), .io_in_bits_operandB('0), .io_in_bits_operandC('0),
        .io_in_bits_operation(rsqrt ? 5'd16 : 5'd15), .io_in_bits_roundingMode(rm),
        .io_in_bits_operationModifier(1'b0), .io_in_bits_exactFunction('0), .io_in_bits_tag('0),
        .io_in_ready(r1), .io_out_valid(v1), .io_out_bits_tag(),
        .io_out_bits_result(repaired), .io_out_bits_status(repaired_flags)
    );

    // Tables are parsed from the ISA manual, independently of both Chisel lanes.
    `include "tables.svh"
    integer e, out_e;
    reg [23:0] sig;
    reg [31:0] y;
    reg [4:0] flags;
    always_comb begin
        flags = 0;
        e = {24'b0, x[30:23]};
        sig = {e != 0, x[22:0]};
        if (e == 0) e = 1;
        for (integer i = 0; i < 23; i++)
            if (!sig[23]) begin
                sig = sig << 1;
                e = e - 1;
            end
        out_e = rsqrt ? ((380 - e) >>> 1) : 253 - e;
        if (&x[30:23] && |x[22:0]) begin
            y = 32'h7fc00000;
            flags = x[22] ? 0 : 5'h10;
        end else if (x[30:0] == 0) begin
            y = {x[31], 31'h7f800000};
            flags = 5'h08;
        end else if (rsqrt && x[31]) begin
            y = 32'h7fc00000;
            flags = 5'h10;
        end else if (&x[30:23]) begin
            y = {x[31], 31'b0};
        end else if (rsqrt) begin
            y = {1'b0, out_e[7:0], vfrsqrt7({e[0], sig[22:17]}), 16'b0};
        end else if (out_e > 254) begin
            flags = 5'h05;
            if (rm == 1 || (rm == 2 && !x[31]) || (rm == 3 && x[31]))
                y = {x[31], 31'h7f7fffff};
            else
                y = {x[31], 31'h7f800000};
        end else if (out_e <= 0) begin
            y = {x[31], 7'b0, {1'b1, vfrec7(sig[22:16]), 16'b0} >> (1 - out_e)};
        end else begin
            y = {x[31], out_e[7:0], vfrec7(sig[22:16]), 16'b0};
        end
    end
    always @(posedge clock) begin
        expected <= y;
        expected_flags <= flags;
    end
endmodule
