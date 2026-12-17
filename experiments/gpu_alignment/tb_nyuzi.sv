`include "defines.svh"
module tb;
  import defines::*;
  bit clk, reset;
  always #1 clk = ~clk;
  decoded_instruction_t inst;
  vector_t operands, result;
  logic [31:0] first;
  wire valid;
  int_execute_stage dut (
    .clk, .reset, .of_operand1('0), .of_operand2(operands), .of_mask_value('1),
    .of_instruction_valid(!reset), .of_instruction(inst), .of_thread_idx('0), .of_subcycle('0),
    .wb_rollback_en(1'b0), .wb_rollback_thread_idx('0),
    .cr_eret_address('{default:0}), .cr_supervisor_en('{default:0}),
    .ix_instruction_valid(valid), .ix_result(result), .ix_instruction(), .ix_mask_value(),
    .ix_thread_idx(), .ix_rollback_en(), .ix_rollback_pc(), .ix_subcycle(), .ix_privileged_op_fault(),
    .ix_perf_uncond_branch(), .ix_perf_cond_branch_taken(), .ix_perf_cond_branch_not_taken()
  );
  initial begin
    inst = '0;
    inst.pipeline_sel = PIPE_INT_ARITH;
    inst.alu_op = OP_RECIPROCAL;
    reset = 1;
    repeat (3) @(negedge clk);
    reset = 0;
    operands = {NUM_VECTOR_LANES{32'h3f800000}};
    @(negedge clk);
    if (!valid || result[0] != 32'h3f800000) $fatal;
    // Exhaust all low 17 bits of each ROM address for exponents 252, 253, 254.
    for (int base = 'h7e000000; base < 'h7f800000; base += 1 << 17) begin
      for (int offset = 0; offset < (1 << 17); offset += NUM_VECTOR_LANES) begin
        for (int i = 0; i < NUM_VECTOR_LANES; i++) operands[i] = base + offset + i;
        @(negedge clk);
        if (!valid) $fatal;
        if (offset == 0) first = result[0];
        for (int i = 0; i < NUM_VECTOR_LANES; i++)
          if (result[i] != first) $fatal(1, "nonconstant bucket at %08x", operands[i]);
      end
      $display("RTL %08x %08x", base, first);
    end
    $finish;
  end
endmodule
