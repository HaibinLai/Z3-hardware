import java.nio.file.{Files, Paths}
import circt.stage.ChiselStage
import opengpu.core.execute.fpu.Fp32EstimateLane

object Emit extends App {
  val sv = ChiselStage.emitSystemVerilog(
    new Fp32EstimateLane(),
    firtoolOpts = Array("-disable-all-randomization", "-strip-debug-info",
      "--lowering-options=disallowLocalVariables,disallowPackedArrays")
  )
  Files.write(Paths.get(args(0)), sv.getBytes("UTF-8"))
}
