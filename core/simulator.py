
from copy import deepcopy
from enum import Enum

from core.config import (
    PipelineConfig,
    TomasuloConfig,
    CacheConfig,
    SimulatorConfig
)

from pipeline.pipeline import RegularPipeline
from tomasulo.tomasulo import Tomasulo


class Architecture(str, Enum):

    PIPELINE = "Regular Pipeline"
    TOMASULO = "Tomasulo"


class SimulationController:

    def __init__(
        self,
        architecture=Architecture.PIPELINE,
        pipeline_config=None,
        tomasulo_config=None,
        cache_config=None,
        simulator_config=None
    ):

        self.architecture = Architecture(
            architecture
        )

        self.pipeline_config = deepcopy(
            pipeline_config or PipelineConfig()
        )

        self.tomasulo_config = deepcopy(
            tomasulo_config or TomasuloConfig()
        )

        self.cache_config = deepcopy(
            cache_config or CacheConfig()
        )

        self.simulator_config = deepcopy(
            simulator_config or SimulatorConfig()
        )

        self.engine = None

        self.program = ""

        self.initial_registers = {}
        self.initial_memory = {}

        self.initial_snapshot = None

        self.loaded = False

        self.history = []
        self.history_index = 0

    # =====================================
    # ARCHITECTURE CREATION
    # =====================================

    def _create_engine(self):

        if self.architecture == Architecture.PIPELINE:

            return RegularPipeline(
                pipeline_config=deepcopy(
                    self.pipeline_config
                ),
                cache_config=deepcopy(
                    self.cache_config
                ),
                simulator_config=deepcopy(
                    self.simulator_config
                )
            )

        return Tomasulo(
            tomasulo_config=deepcopy(
                self.tomasulo_config
            ),
            cache_config=deepcopy(
                self.cache_config
            ),
            simulator_config=deepcopy(
                self.simulator_config
            )
        )

    # =====================================
    # ARCHITECTURE SELECTION
    # =====================================

    def select_architecture(self, architecture):

        architecture = Architecture(
            architecture
        )

        if architecture == self.architecture:

            return self.get_state()

        previous_engine = self.engine

        previous_architecture = self.architecture

        self.architecture = architecture

        try:

            if self.loaded:

                self.load_program(
                    self.program,
                    self.initial_registers,
                    self.initial_memory
                )

            else:

                self.engine = None

                self.history = []

                self.history_index = 0

        except Exception:

            self.architecture = (
                previous_architecture
            )

            self.engine = previous_engine

            raise

        return self.get_state()

    # =====================================
    # CONFIGURATION
    # =====================================

    def configure(
        self,
        pipeline_config=None,
        tomasulo_config=None,
        cache_config=None,
        simulator_config=None
    ):

        previous_configs = (
            self.pipeline_config,
            self.tomasulo_config,
            self.cache_config,
            self.simulator_config
        )

        if pipeline_config is not None:

            self.pipeline_config = deepcopy(
                pipeline_config
            )

        if tomasulo_config is not None:

            self.tomasulo_config = deepcopy(
                tomasulo_config
            )

        if cache_config is not None:

            self.cache_config = deepcopy(
                cache_config
            )

        if simulator_config is not None:

            self.simulator_config = deepcopy(
                simulator_config
            )

        try:

            if self.loaded:

                self.load_program(
                    self.program,
                    self.initial_registers,
                    self.initial_memory
                )

        except Exception:

            (
                self.pipeline_config,
                self.tomasulo_config,
                self.cache_config,
                self.simulator_config
            ) = previous_configs

            raise

        return self.get_state()

    # =====================================
    # PROGRAM INITIALIZATION
    # =====================================

    def load_program(
        self,
        program,
        initial_registers=None,
        initial_memory=None
    ):

        if not isinstance(program, str):

            raise ValueError(
                "Program must contain assembly text"
            )

        register_values = dict(
            initial_registers or {}
        )

        memory_values = dict(
            initial_memory or {}
        )

        # Build and validate the new engine
        # before replacing the active one.

        new_engine = self._create_engine()

        new_engine.load_program(program)

        if not new_engine.program:

            raise ValueError(
                "Program contains no instructions"
            )

        for register, value in (
            register_values.items()
        ):

            new_engine.registers.write(
                register,
                value
            )

        for address, value in (
            memory_values.items()
        ):

            new_engine.memory.write(
                address,
                value
            )

        # Replace the active engine only
        # after initialization succeeds.

        self.engine = new_engine

        self.program = program

        self.initial_registers = (
            register_values
        )

        self.initial_memory = (
            memory_values
        )

        self.loaded = True

        # Save the complete initial state,
        # including the initialized memory.

        self.initial_snapshot = deepcopy(
            self.engine
        )

        self.history = [
            deepcopy(self.engine)
        ]

        self.history_index = 0

        return self.get_state()

    def _require_loaded(self):

        if not self.loaded or self.engine is None:

            raise RuntimeError(
                "Load a program first"
            )

    # =====================================
    # FORWARD ONE CYCLE
    # =====================================

    def step(self):

        self._require_loaded()

        # If the user previously moved backward,
        # restore the already-recorded next cycle.

        if self.history_index < len(self.history) - 1:

            self.history_index += 1

            self.engine = deepcopy(
                self.history[self.history_index]
            )

            return self.get_state()

        if self.engine.is_finished():

            return self.get_state()

        # Execute exactly one clock cycle.

        self.engine.step()

        self.history.append(
            deepcopy(self.engine)
        )

        self.history_index += 1

        return self.get_state()

    # =====================================
    # BACKWARD ONE CYCLE
    # =====================================

    def previous_cycle(self):

        self._require_loaded()

        if self.history_index == 0:

            return self.get_state()

        self.history_index -= 1

        self.engine = deepcopy(
            self.history[self.history_index]
        )

        return self.get_state()

    # =====================================
    # NAVIGATE TO A SAVED CYCLE
    # =====================================

    def get_previous_state(self):
        """Engine state one cycle before the current one, or None."""

        if not self.loaded or self.history_index == 0:
            return None

        return self.history[self.history_index - 1].get_state()

    def go_to_cycle(self, cycle):

        self._require_loaded()

        if not isinstance(cycle, int):

            raise ValueError(
                "Cycle must be an integer"
            )

        if not 0 <= cycle < len(self.history):

            raise ValueError(
                f"Cycle {cycle} is not recorded"
            )

        self.history_index = cycle

        self.engine = deepcopy(
            self.history[self.history_index]
        )

        return self.get_state()

    # =====================================
    # RUN THE COMPLETE PROGRAM
    # =====================================

    def run(self, max_cycles=None):

        self._require_loaded()

        limit = (
            max_cycles
            if max_cycles is not None
            else self.simulator_config.max_cycles
        )

        if limit <= 0:

            raise ValueError(
                "Cycle limit must be positive"
            )

        executed = 0

        while not self.engine.is_finished():

            if executed >= limit:

                raise RuntimeError(
                    "Simulation exceeded cycle limit"
                )

            self.step()

            executed += 1

        return self.get_state()

    # =====================================
    # RESET SIMULATION
    # =====================================

    def reset(self):

        self._require_loaded()

        # Restore the exact original state.
        # Do not rebuild memory from scratch.

        self.engine = deepcopy(
            self.initial_snapshot
        )

        self.history = [
            deepcopy(self.engine)
        ]

        self.history_index = 0

        return self.get_state()

    # =====================================
    # SIMULATION PROPERTIES
    # =====================================

    @property
    def cycle(self):

        if self.engine is None:

            return 0

        return self.engine.cycle

    @property
    def can_go_previous(self):

        return (
            self.loaded
            and self.history_index > 0
        )

    @property
    def can_go_next(self):

        if not self.loaded:

            return False

        return (
            self.history_index
            < len(self.history) - 1

            or not self.engine.is_finished()
        )

    def is_finished(self):

        if not self.loaded:

            return False

        return self.engine.is_finished()

    # =====================================
    # PERFORMANCE STATISTICS
    # =====================================

    def get_statistics(self):

        if self.engine is None:

            return {
                "cycles": 0,
                "instructions": 0,
                "stalls": 0,
                "flushes": 0,
                "cpi": 0.0,
                "ipc": 0.0,
                "cache_hits": 0,
                "cache_misses": 0,
                "cache_hit_rate": 0.0,
                "branch_accuracy": 0.0,
                "branch_predictions": 0
            }

        cycles = self.engine.cycle

        instructions = (
            self.engine.completed_instructions
        )

        cpi = (
            cycles / instructions
            if instructions > 0
            else 0.0
        )

        ipc = (
            instructions / cycles
            if cycles > 0
            else 0.0
        )

        return {
            "cycles": cycles,

            "instructions": instructions,

            "stalls": self.engine.stall_count,

            "flushes": self.engine.flush_count,

            "cpi": cpi,

            "ipc": ipc,

            "cache_hits": self.engine.cache.hits,

            "cache_misses": self.engine.cache.misses,

            "cache_hit_rate": (
                self.engine.cache.hit_rate
            ),

            "branch_accuracy": (
                self.engine.predictor.accuracy
            ),

            "branch_predictions": (
                self.engine.predictor.total_predictions
            )
        }

    # =====================================
    # GUI STATE
    # =====================================

    def get_state(self):

        if self.engine is None:

            state = {}

        else:

            state = self.engine.get_state()

        state.update({

            "architecture": (
                self.architecture.value
            ),

            "loaded": self.loaded,

            "cycle": self.cycle,

            "finished": self.is_finished(),

            "can_go_previous": (
                self.can_go_previous
            ),

            "can_go_next": (
                self.can_go_next
            ),

            "history_index": (
                self.history_index
            ),

            "last_recorded_cycle": (
                len(self.history) - 1
                if self.history
                else 0
            ),

            "statistics": self.get_statistics()
        })

        # Provide consistent keys for both
        # architectures to simplify the GUI.

        state.setdefault(
            "instruction_status", []
        )

        state.setdefault(
            "pipeline_stages", []
        )

        state.setdefault(
            "reservation_stations", []
        )

        state.setdefault(
            "load_buffers", []
        )

        state.setdefault(
            "store_buffers", []
        )

        state.setdefault(
            "register_status", {}
        )

        state.setdefault(
            "address_unit", {}
        )

        state.setdefault(
            "common_data_bus", {}
        )

        state.setdefault(
            "registers", {}
        )

        state.setdefault(
            "memory", {}
        )

        state.setdefault(
            "cache", {}
        )

        state.setdefault(
            "branch_predictor", {}
        )

        state.setdefault(
            "events", []
        )

        return deepcopy(state)

    def print_timing_table(self):

        self._require_loaded()

        self.engine.print_timing_table()
