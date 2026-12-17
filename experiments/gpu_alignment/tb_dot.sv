// One request at a time. Drive the same exact values into both datapaths.
module tb;
  import VX_tcu_pkg::*;
  localparam N = TCU_TC_K;
  bit clk, reset, in_valid;
  always #1 clk = ~clk;
  logic [31:0] a[N], b[N], c;
  wire [N-1:0][31:0] a_tf, b_tf;
  wire [31:0] vx, vt;
  wire ready, out_valid;
  for (genvar j = 0; j < N; j++) begin
    // Vortex takes sign/exponent/fraction in bits 18:0, one value per word.
    assign a_tf[j] = a[j] >> 13;
    assign b_tf[j] = b[j] >> 13;
  end

  VX_tcu_fedp_tfr #(.N(N), .LATENCY(4), .W(25), .LANE_MASK(0), .USE_DSP(0)) vortex (
    .clk, .reset, .enable(1'b1), .vld_mask('1),
    .fmt_s(5'(TCU_TF32_ID)), .fmt_d(5'(TCU_FP32_ID)),
    .a_row(a_tf), .b_col(b_tf), .c_val(c), .d_val(vx)
  );

  TCDotProduct ventus (
    .clock(clk), .reset, .io_in_ready(ready), .io_in_valid(in_valid), .io_out_ready(1'b1),
    .io_in_bits_rm(3'b0), .io_in_bits_c(c),
    .io_in_bits_a_0(a[0]), .io_in_bits_a_1(a[1]), .io_in_bits_a_2(a[2]), .io_in_bits_a_3(a[3]),
    .io_in_bits_b_0(b[0]), .io_in_bits_b_1(b[1]), .io_in_bits_b_2(b[2]), .io_in_bits_b_3(b[3]),
`ifdef EIGHT
    .io_in_bits_a_4(a[4]), .io_in_bits_a_5(a[5]), .io_in_bits_a_6(a[6]), .io_in_bits_a_7(a[7]),
    .io_in_bits_b_4(b[4]), .io_in_bits_b_5(b[5]), .io_in_bits_b_6(b[6]), .io_in_bits_b_7(b[7]),
`endif
    .io_out_valid(out_valid), .io_out_bits_result(vt), .io_out_bits_fflags()
  );

  integer fd;
  logic [31:0] vx_sample;
  initial begin
`ifdef EIGHT
    if (N != 8) $fatal;
`else
    if (N != 4) $fatal;
`endif
    fd = $fopen("dot.hex", "r");
    if (fd == 0) $fatal;
    reset = 1;
    repeat (3) @(negedge clk);
    reset = 0;
    while ($fscanf(fd, "%h", a[0]) == 1) begin
      for (int i = 1; i < N; i++)
        if ($fscanf(fd, "%h", a[i]) != 1) $fatal;
      for (int i = 0; i < N; i++) begin
        if ($fscanf(fd, "%h", b[i]) != 1) $fatal;
        if (a[i][12:0] != 0 || b[i][12:0] != 0) $fatal(1, "inexact TF32 input");
      end
      if ($fscanf(fd, "%h", c) != 1) $fatal;
      in_valid = 1;
      @(posedge clk);
      if (!ready || out_valid) $fatal(1, "unexpected Ventus handshake");
      @(negedge clk);
      in_valid = 0;
      repeat (3) @(negedge clk);
      vx_sample = vx;
      for (int k = 0; k < 32 && !out_valid; k++) @(negedge clk);
      if (!out_valid || vx_sample != vx) $fatal(1, "timeout or unstable output");
      $display("DOT %08x %08x", vx_sample, vt);
      @(negedge clk);
    end
    $finish;
  end
endmodule
