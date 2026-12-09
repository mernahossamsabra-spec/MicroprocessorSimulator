
from core.simulator import (
    Architecture,
    SimulationController
)

from core.config import (
    CacheConfig,
    SimulatorConfig
)


controller = SimulationController(

    cache_config=CacheConfig(
        hit_latency=1,
        miss_penalty=0
    ),

    simulator_config=SimulatorConfig(
        random_seed=42
    )
)


program = """
    DADDI R1, R0, 5
    DADDI R2, R0, 10
    DADD R3, R1, R2
"""


# =====================================
# REGULAR PIPELINE
# =====================================

controller.load_program(program)

controller.run()

print("\nREGULAR PIPELINE\n")

controller.print_timing_table()

print("\nStatistics:")

for name, value in (
    controller.get_statistics().items()
):

    print(name, "=", value)

print(
    "\nR3 =",
    controller.engine.registers.read("R3")
)


# =====================================
# PREVIOUS CYCLE
# =====================================

print("\nGOING BACK ONE CYCLE\n")

controller.previous_cycle()

print("Cycle:", controller.cycle)

print(
    "R3 =",
    controller.engine.registers.read("R3")
)


# =====================================
# NEXT CYCLE
# =====================================

print("\nGOING FORWARD ONE CYCLE\n")

controller.step()

print("Cycle:", controller.cycle)

print(
    "R3 =",
    controller.engine.registers.read("R3")
)


# =====================================
# SWITCH TO TOMASULO
# =====================================

controller.select_architecture(
    Architecture.TOMASULO
)

print("\nSWITCHED TO TOMASULO\n")

print("Cycle:", controller.cycle)

print(
    "R3 before execution:",
    controller.engine.registers.read("R3")
)

controller.run()

controller.print_timing_table()

print(
    "\nR3 =",
    controller.engine.registers.read("R3")
)

print("\nStatistics:")

for name, value in (
    controller.get_statistics().items()
):

    print(name, "=", value)


# =====================================
# RESET
# =====================================

controller.reset()

print("\nSIMULATION RESET\n")

print("Cycle:", controller.cycle)

print(
    "R3 =",
    controller.engine.registers.read("R3")
)

print(
    "Branch predictor:",
    controller.engine.predictor.bits
)
