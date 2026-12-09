
from core.config import (
    CacheConfig,
    SimulatorConfig
)

from pipeline.pipeline import RegularPipeline


pipeline = RegularPipeline(

    cache_config=CacheConfig(
        hit_latency=1,
        miss_penalty=0
    ),

    simulator_config=SimulatorConfig(
        random_seed=42
    )
)


program = """
    LD R1, 0(R2)
    DADDI R1, R1, 1
    SD R1, 0(R2)
    DADDI R2, R2, 4
    DSUB R4, R3, R2
"""


pipeline.load_program(program)

# Initial values
pipeline.registers.write("R2", 0)
pipeline.registers.write("R3", 12)

pipeline.memory.write(0, 5)

# Run the simulation
pipeline.run()

print("\nINSTRUCTION TIMING TABLE\n")

pipeline.print_timing_table()

print("\nFINAL REGISTER VALUES\n")

for register in ("R1", "R2", "R3", "R4"):

    print(
        register,
        "=",
        pipeline.registers.read(register)
    )

print("\nMEMORY\n")

print(
    "Memory[0] =",
    pipeline.memory.read(0)
)

print("\nCACHE STATISTICS\n")

print("Hits:", pipeline.cache.hits)
print("Misses:", pipeline.cache.misses)

print("\nSIMULATION STATISTICS\n")

print("Total cycles:", pipeline.cycle)
print("Total stalls:", pipeline.stall_count)

print(
    "Completed instructions:",
    pipeline.completed_instructions
)

print("\nSIMULATION EVENTS\n")

for event in pipeline.event_history:

    print(
        f"Cycle {event['cycle']}: "
        f"{event['message']}"
    )
