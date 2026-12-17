import circt.stage.ChiselStage
import java.nio.file.{Files, Paths}

// Elaborate a single dot unit as instantiated in the FPUv2 tensor array.
object Emit extends App {
  for (n <- Seq(4, 8)) {
    val sv = ChiselStage.emitSystemVerilog(
      new FPUv2.TCDotProduct(n, 8, 24),
      firtoolOpts = Array("-disable-all-randomization", "-strip-debug-info")
    )
    Files.write(Paths.get(args(0), s"ventus$n.sv"), sv.getBytes("UTF-8"))
  }
}
