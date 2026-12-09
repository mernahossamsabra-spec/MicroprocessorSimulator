
from core.config import (
    TomasuloConfig,
    CacheConfig,
    SimulatorConfig
)

from tomasulo.tomasulo import Tomasulo


simulator = Tomasulo(

    tomasulo_config=TomasuloConfig(
        add_latency=4,
        multiply_latency=7,
        divide_latency=12
    ),

    cache_config=CacheConfig(
        hit_latency=1,
        miss_penalty=5
    ),

    simulator_config=SimulatorConfig(
        random_seed=42
    )
)


program = """
    MUL.D F0, F2, F4
    ADD.D F6, F0, F8
    ADD.D F10, F12, F14
    S.D F6, 0(R1)
    L.D F16, 0(R1)
"""


simulator.load_program(program)


# Initial register values

simulator.registers.write("F2", 5)

simulator.registers.write("F4", 4)

simulator.registers.write("F8", 3)

simulator.registers.write("F12", 2)

simulator.registers.write("F14", 6)

simulator.registers.write("R1", 100)


# Run the simulator

simulator.run()


print("\nTOMASULO INSTRUCTION STATUS\n")

simulator.print_timing_table()


print("\nFINAL REGISTER VALUES\n")

for register in (
    "F0",
    "F6",
    "F10",
    "F16"
):

    print(
        register,
        "=",
        simulator.registers.read(register)
    )


print("\nFINAL RESERVATION STATIONS\n")

for station in simulator.station_bank.stations:

    print(
        station.name,
        "Busy =", int(station.busy),
        "Op =", station.op,
        "Vj =", station.Vj,
        "Vk =", station.Vk,
        "Qj =", station.Qj,
        "Qk =", station.Qk
    )


print("\nMEMORY\n")

print(
    "Memory[100] =",
    simulator.memory.read(100)
)


print("\nCDB HISTORY\n")

for event in simulator.cdb.history:

    print(
        f"Cycle {event['cycle']}: "
        f"{event['tag']} = {event['value']}"
    )


print("\nCACHE STATISTICS\n")

print("Hits:", simulator.cache.hits)

print("Misses:", simulator.cache.misses)


print("\nSIMULATION STATISTICS\n")

print("Total cycles:", simulator.cycle)

print(
    "Completed instructions:",
    simulator.completed_instructions
)

print(
    "Total stalls:",
    simulator.stall_count
)


print("\nSIMULATION EVENTS\n")

for event in simulator.event_history:

    print(
        f"Cycle {event['cycle']}: "
        f"{event['message']}"
    )
