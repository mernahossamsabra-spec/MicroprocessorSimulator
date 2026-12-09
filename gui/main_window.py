
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QFormLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QPlainTextEdit,
    QSpinBox,
    QSlider,
    QGroupBox,
    QTabWidget,
    QStackedWidget,
    QSplitter,
    QMessageBox,
    QScrollArea,
    QFileDialog
)

from PySide6.QtCore import Qt, QTimer

from core.config import (
    PipelineConfig,
    TomasuloConfig,
    CacheConfig,
    SimulatorConfig
)

from core.simulator import (
    Architecture,
    SimulationController
)

from gui.pipeline_view import PipelineView
from gui.tomasulo_view import TomasuloView
from gui.hardware_view import HardwareView


EXAMPLES = {

    "Integer Forwarding": {

        "program": (
            "DADDI R1, R0, 5\n"
            "DADDI R2, R0, 10\n"
            "DADD R3, R1, R2"
        ),

        "registers": "",

        "memory": ""
    },

    "Tutorial 2 - Exercise 1": {

        "program": (
            "LOOP: LD R1, 0(R2)\n"
            "DADDI R1, R1, 1\n"
            "SD R1, 0(R2)\n"
            "DADDI R2, R2, 4\n"
            "DSUB R4, R3, R2\n"
            "BNEZ R4, LOOP"
        ),

        "registers": "R2=0\nR3=396",

        "memory": ""
    },

    "Tutorial 2 - Exercise 2": {

        "program": (
            "MUL.D F0, F4, F6\n"
            "NOP\n"
            "NOP\n"
            "ADD.D F2, F4, F6\n"
            "NOP\n"
            "NOP\n"
            "L.D F2, 0(R2)"
        ),

        "registers": "F4=3\nF6=2\nR2=0",

        "memory": "0=7"
    },

    "Tomasulo Dependencies": {

        "program": (
            "MUL.D F0, F2, F4\n"
            "ADD.D F6, F0, F8\n"
            "ADD.D F10, F12, F14\n"
            "S.D F6, 0(R1)\n"
            "L.D F16, 0(R1)"
        ),

        "registers": (
            "F2=5\n"
            "F4=4\n"
            "F8=3\n"
            "F12=2\n"
            "F14=6\n"
            "R1=100"
        ),

        "memory": ""
    },

    "Parallel Memory Operations": {

        "program": (
            "LD R1, 0(R0)\n"
            "LD R2, 32(R0)\n"
            "LD R3, 4(R0)"
        ),

        "registers": "",

        "memory": (
            "0=5\n"
            "32=8\n"
            "4=7"
        )
    },

    "Address Conflict": {

        "program": (
            "SD R1, 100(R0)\n"
            "LD R2, 100(R0)\n"
            "SD R3, 100(R0)\n"
            "LD R4, 100(R0)"
        ),

        "registers": "R1=25\nR3=50",

        "memory": "100=7"
    },

    "Pipelined Division": {

        "program": (
            "DIV.D F0, F2, F4\n"
            "DIV.D F6, F8, F10\n"
            "ADD.D F12, F0, F6"
        ),

        "registers": (
            "F2=20\n"
            "F4=4\n"
            "F8=30\n"
            "F10=5"
        ),

        "memory": ""
    },

    "Branch Prediction": {

        "program": (
            "LOOP: DADDI R1, R1, -1\n"
            "BNEZ R1, LOOP"
        ),

        "registers": "R1=5",

        "memory": ""
    }
}


class MainWindow(QMainWindow):

    def __init__(self):

        super().__init__()

        self.setWindowTitle(
            "Microprocessor Architecture Simulator"
        )

        self.resize(1450, 900)

        self.controller = SimulationController()

        self.timer = QTimer(self)

        self.timer.timeout.connect(
            self.auto_step
        )

        self.config_fields = {}

        self.stat_labels = {}

        self.build_ui()

        self.load_example()

        self.refresh(self.controller.get_state())

    # =====================================
    # MAIN USER INTERFACE
    # =====================================

    def build_ui(self):

        central = QWidget()

        self.setCentralWidget(central)

        root = QVBoxLayout(central)

        root.setContentsMargins(
            12, 12, 12, 12
        )

        # Application title

        title = QLabel(
            "MICROPROCESSOR ARCHITECTURE SIMULATOR"
        )

        title.setStyleSheet(
            "font-size: 23px;"
            "font-weight: bold;"
            "color: #93C5FD;"
        )

        root.addWidget(title)

        subtitle = QLabel(
            "CSEN 702 | Regular Pipeline & Tomasulo"
        )

        subtitle.setStyleSheet(
            "color: #94A3B8;"
        )

        root.addWidget(subtitle)

        # Main horizontal splitter

        splitter = QSplitter(
            Qt.Orientation.Horizontal
        )

        root.addWidget(splitter, 1)

        # Left side: inputs and configurations

        left_scroll = QScrollArea()

        left_scroll.setWidgetResizable(True)

        left_scroll.setMinimumWidth(315)

        left_widget = QWidget()

        left_layout = QVBoxLayout(left_widget)

        self.build_inputs(left_layout)

        self.build_configuration(left_layout)

        left_layout.addStretch()

        left_scroll.setWidget(left_widget)

        splitter.addWidget(left_scroll)

        # Right side: visualization

        right_widget = QWidget()

        right_layout = QVBoxLayout(
            right_widget
        )

        self.build_controls(right_layout)

        self.build_statistics(right_layout)

        self.build_views(right_layout)

        splitter.addWidget(right_widget)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        splitter.setSizes([340, 1100])

        self.statusBar().showMessage(
            "Ready — Load a program to begin"
        )

    # =====================================
    # PROGRAM INPUT
    # =====================================

    def build_inputs(self, layout):

        group = QGroupBox("Program Input")

        form = QVBoxLayout(group)

        form.addWidget(
            QLabel("Architecture")
        )

        self.architecture_combo = QComboBox()

        self.architecture_combo.addItems([
            Architecture.PIPELINE.value,
            Architecture.TOMASULO.value
        ])

        self.architecture_combo.currentTextChanged.connect(
            self.change_architecture
        )

        form.addWidget(
            self.architecture_combo
        )

        form.addWidget(
            QLabel("Example Programs")
        )

        self.example_combo = QComboBox()

        self.example_combo.addItems(
            list(EXAMPLES.keys())
        )

        self.example_combo.currentTextChanged.connect(
            self.load_example
        )

        form.addWidget(
            self.example_combo
        )

        form.addWidget(
            QLabel("Assembly Instructions")
        )

        self.program_editor = QPlainTextEdit()

        self.program_editor.setMinimumHeight(170)

        self.program_editor.setPlaceholderText(
            "Enter assembly instructions..."
        )

        form.addWidget(
            self.program_editor
        )

        file_buttons = QHBoxLayout()

        open_button = QPushButton("Open")

        open_button.clicked.connect(
            self.open_program_file
        )

        save_button = QPushButton("Save")

        save_button.clicked.connect(
            self.save_program_file
        )

        file_buttons.addWidget(open_button)
        file_buttons.addWidget(save_button)

        form.addLayout(file_buttons)

        # Initial register values

        form.addWidget(
            QLabel("Initial Registers")
        )

        self.register_editor = QPlainTextEdit()

        self.register_editor.setMaximumHeight(115)

        self.register_editor.setPlaceholderText(
            "R1=100\nF2=5.0\nF4=4.0"
        )

        form.addWidget(
            self.register_editor
        )

        # Initial memory overrides

        form.addWidget(
            QLabel("Initial Memory Overrides")
        )

        self.memory_editor = QPlainTextEdit()

        self.memory_editor.setMaximumHeight(85)

        self.memory_editor.setPlaceholderText(
            "0=5\n100=7"
        )

        form.addWidget(
            self.memory_editor
        )

        note = QLabel(
            "One assignment per line. "
            "Unspecified memory locations "
            "contain random values from 1 to 10."
        )

        note.setWordWrap(True)

        note.setStyleSheet(
            "color: #94A3B8;"
        )

        form.addWidget(note)

        layout.addWidget(group)

    # =====================================
    # CONFIGURATION INPUTS
    # =====================================

    def add_config_field(
        self,
        layout,
        key,
        label,
        default,
        minimum=1,
        maximum=1000
    ):

        field = QSpinBox()

        field.setRange(
            minimum, maximum
        )

        field.setValue(default)

        self.config_fields[key] = field

        layout.addRow(
            label,
            field
        )

        return field

    def build_configuration(self, layout):

        # Functional unit latencies

        latency_group = QGroupBox(
            "Functional Unit Latencies"
        )

        latency_form = QFormLayout(
            latency_group
        )

        self.add_config_field(
            latency_form,
            "integer_latency",
            "Integer",
            1,
            1,
            1
        )

        self.add_config_field(
            latency_form,
            "add_latency",
            "ADD / SUB",
            4
        )

        self.add_config_field(
            latency_form,
            "multiply_latency",
            "MUL",
            7
        )

        self.add_config_field(
            latency_form,
            "divide_latency",
            "DIV",
            12
        )

        layout.addWidget(latency_group)

        # Cache configuration

        cache_group = QGroupBox(
            "Cache Configuration"
        )

        cache_form = QFormLayout(
            cache_group
        )

        self.add_config_field(
            cache_form,
            "cache_lines",
            "Cache lines",
            8,
            1,
            256
        )

        self.add_config_field(
            cache_form,
            "block_size",
            "Block size",
            16,
            1,
            256
        )

        self.add_config_field(
            cache_form,
            "hit_latency",
            "Hit latency",
            1
        )

        self.add_config_field(
            cache_form,
            "miss_penalty",
            "Miss penalty",
            10,
            0
        )

        cache_form.addRow(
            "Mapping",
            QLabel("Direct-mapped")
        )

        cache_form.addRow(
            "Write hit",
            QLabel("Write-through")
        )

        cache_form.addRow(
            "Write miss",
            QLabel("Write-allocate")
        )

        layout.addWidget(cache_group)

        # Tomasulo settings

        self.tomasulo_group = QGroupBox(
            "Tomasulo Configuration"
        )

        tomasulo_form = QFormLayout(
            self.tomasulo_group
        )

        settings = [
            ("integer_stations", "Integer RS", 3),
            ("add_stations", "Addition RS", 3),
            ("multiply_stations", "Multiply RS", 2),
            ("divide_stations", "Division RS", 2),
            ("load_buffers", "Load buffers", 3),
            ("store_buffers", "Store buffers", 3),
            ("address_latency", "Address latency", 1),
            ("cdb_count", "CDB count", 1)
        ]

        for key, label, default in settings:

            self.add_config_field(
                tomasulo_form,
                key,
                label,
                default,
                1,
                32
            )

        tomasulo_form.addRow(
            "Memory operations",
            QLabel("2 parallel")
        )

        layout.addWidget(
            self.tomasulo_group
        )

        self.tomasulo_group.setVisible(False)

        # General configuration

        general_group = QGroupBox(
            "General Configuration"
        )

        general_form = QFormLayout(
            general_group
        )

        self.add_config_field(
            general_form,
            "memory_size",
            "Memory size",
            1024,
            16,
            65536
        )

        self.add_config_field(
            general_form,
            "seed",
            "Random seed",
            42,
            0,
            999999
        )

        self.add_config_field(
            general_form,
            "max_cycles",
            "Cycle limit",
            10000,
            1,
            100000
        )

        general_form.addRow(
            "Initial predictor",
            QLabel("11 — Taken")
        )

        layout.addWidget(general_group)

    # =====================================
    # SIMULATION CONTROLS
    # =====================================

    def build_controls(self, layout):

        group = QGroupBox(
            "Simulation Controls"
        )

        controls = QVBoxLayout(group)

        buttons = QHBoxLayout()

        self.load_button = QPushButton(
            "Load Program"
        )

        self.previous_button = QPushButton(
            "Previous"
        )

        self.next_button = QPushButton(
            "Next Cycle"
        )

        self.run_button = QPushButton(
            "Run All"
        )

        self.pause_button = QPushButton(
            "Pause"
        )

        self.reset_button = QPushButton(
            "Reset"
        )

        button_actions = [
            (self.load_button, self.start_simulation),
            (self.previous_button, self.previous_cycle),
            (self.next_button, self.next_cycle),
            (self.run_button, self.run_simulation),
            (self.pause_button, self.pause_simulation),
            (self.reset_button, self.reset_simulation)
        ]

        for button, action in button_actions:

            button.clicked.connect(action)

            buttons.addWidget(button)

        controls.addLayout(buttons)

        navigation = QHBoxLayout()

        self.cycle_label = QLabel(
            "Cycle: 0"
        )

        self.cycle_label.setStyleSheet(
            "font-size: 17px;"
            "font-weight: bold;"
            "color: #60A5FA;"
        )

        navigation.addWidget(
            self.cycle_label
        )

        self.cycle_slider = QSlider(
            Qt.Orientation.Horizontal
        )

        self.cycle_slider.setRange(0, 0)

        self.cycle_slider.valueChanged.connect(
            self.navigate_cycle
        )

        navigation.addWidget(
            self.cycle_slider, 1
        )

        navigation.addWidget(
            QLabel("Delay (ms)")
        )

        self.speed = QSpinBox()

        self.speed.setRange(
            20, 2000
        )

        self.speed.setValue(150)

        self.speed.valueChanged.connect(
            self.change_speed
        )

        navigation.addWidget(self.speed)

        controls.addLayout(navigation)

        layout.addWidget(group)

    # =====================================
    # PERFORMANCE STATISTICS
    # =====================================

    def build_statistics(self, layout):

        group = QGroupBox(
            "Performance Statistics"
        )

        grid = QGridLayout(group)

        fields = [
            ("cycles", "Cycles"),
            ("instructions", "Completed"),
            ("stalls", "Stalls"),
            ("flushes", "Flushes"),
            ("cpi", "CPI"),
            ("ipc", "IPC"),
            ("cache_hits", "Cache Hits"),
            ("cache_misses", "Cache Misses"),
            ("cache_hit_rate", "Hit Rate"),
            ("branch_accuracy", "Branch Accuracy")
        ]

        for index, (key, name) in enumerate(fields):

            widget = QWidget()

            card = QVBoxLayout(widget)

            card.setContentsMargins(
                6, 4, 6, 4
            )

            caption = QLabel(name)

            caption.setStyleSheet(
                "color: #94A3B8;"
            )

            value = QLabel("0")

            value.setStyleSheet(
                "font-size: 22px;"
                "font-weight: bold;"
                "color: #60A5FA;"
            )

            card.addWidget(caption)
            card.addWidget(value)

            self.stat_labels[key] = value

            grid.addWidget(
                widget,
                index // 5,
                index % 5
            )

        layout.addWidget(group)

    # =====================================
    # SIMULATION VISUALIZATION
    # =====================================

    def build_views(self, layout):

        splitter = QSplitter(
            Qt.Orientation.Vertical
        )

        self.view_stack = QStackedWidget()

        self.pipeline_view = PipelineView()

        self.tomasulo_view = TomasuloView()

        self.view_stack.addWidget(
            self.pipeline_view
        )

        self.view_stack.addWidget(
            self.tomasulo_view
        )

        splitter.addWidget(
            self.view_stack
        )

        self.hardware_view = HardwareView()

        splitter.addWidget(
            self.hardware_view
        )

        event_group = QGroupBox(
            "Simulation Event Log"
        )

        event_layout = QVBoxLayout(
            event_group
        )

        self.event_log = QPlainTextEdit()

        self.event_log.setReadOnly(True)

        self.event_log.setMaximumBlockCount(
            10000
        )

        event_layout.addWidget(
            self.event_log
        )

        splitter.addWidget(event_group)

        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 3)
        splitter.setStretchFactor(2, 2)

        splitter.setSizes([
            330, 260, 160
        ])

        layout.addWidget(splitter, 1)

    # =====================================
    # EXAMPLE PROGRAMS AND FILES
    # =====================================

    def load_example(self, *_):

        example = EXAMPLES[
            self.example_combo.currentText()
        ]

        self.program_editor.setPlainText(
            example["program"]
        )

        self.register_editor.setPlainText(
            example["registers"]
        )

        self.memory_editor.setPlainText(
            example["memory"]
        )

    def open_program_file(self):

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Assembly Program",
            "",
            "Assembly Files (*.asm *.txt);;"
            "All Files (*)"
        )

        if path:

            try:

                with open(
                    path,
                    "r",
                    encoding="utf-8"
                ) as file:

                    self.program_editor.setPlainText(
                        file.read()
                    )

            except Exception as error:

                self.show_error(error)

    def save_program_file(self):

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Assembly Program",
            "program.asm",
            "Assembly Files (*.asm);;"
            "Text Files (*.txt)"
        )

        if path:

            try:

                with open(
                    path,
                    "w",
                    encoding="utf-8"
                ) as file:

                    file.write(
                        self.program_editor.toPlainText()
                    )

            except Exception as error:

                self.show_error(error)

    # =====================================
    # INPUT PARSING
    # =====================================

    @staticmethod
    def parse_number(text):

        text = text.strip()

        try:

            if text.lower().lstrip("+-").startswith("0x"):
                return int(text, 16)

            return int(text, 10)

        except ValueError:

            return float(text)

    def parse_assignments(
        self,
        text,
        memory=False
    ):

        result = {}

        for line in text.splitlines():

            line = line.split("#")[0].strip()

            if not line:
                continue

            if "=" not in line:

                raise ValueError(
                    f"Invalid assignment: {line}"
                )

            key, value = line.split("=", 1)

            key = key.strip()

            if memory:

                key = self.parse_number(key)

                if not isinstance(key, int):

                    raise ValueError(
                        "Memory address must be integer"
                    )

            else:

                key = key.upper()

            result[key] = (
                self.parse_number(value)
            )

        return result

    def config_value(self, name):

        return self.config_fields[name].value()

    # =====================================
    # LOAD AND CONFIGURE SIMULATION
    # =====================================

    def start_simulation(self):

        self.timer.stop()

        try:

            value = self.config_value

            pipeline_config = PipelineConfig(
                integer_latency=value(
                    "integer_latency"
                ),
                add_latency=value(
                    "add_latency"
                ),
                multiply_latency=value(
                    "multiply_latency"
                ),
                divide_latency=value(
                    "divide_latency"
                ),
                forwarding_enabled=True
            )

            tomasulo_config = TomasuloConfig(
                integer_stations=value(
                    "integer_stations"
                ),
                add_stations=value(
                    "add_stations"
                ),
                multiply_stations=value(
                    "multiply_stations"
                ),
                divide_stations=value(
                    "divide_stations"
                ),
                load_buffers=value(
                    "load_buffers"
                ),
                store_buffers=value(
                    "store_buffers"
                ),
                integer_latency=value(
                    "integer_latency"
                ),
                add_latency=value(
                    "add_latency"
                ),
                multiply_latency=value(
                    "multiply_latency"
                ),
                divide_latency=value(
                    "divide_latency"
                ),
                address_latency=value(
                    "address_latency"
                ),
                max_memory_operations=2,
                cdb_count=value("cdb_count")
            )

            cache_config = CacheConfig(
                number_of_blocks=value(
                    "cache_lines"
                ),
                block_size=value(
                    "block_size"
                ),
                hit_latency=value(
                    "hit_latency"
                ),
                miss_penalty=value(
                    "miss_penalty"
                )
            )

            simulator_config = SimulatorConfig(
                memory_size=value(
                    "memory_size"
                ),
                random_seed=value("seed"),
                initial_branch_prediction=3,
                max_cycles=value(
                    "max_cycles"
                )
            )

            registers = self.parse_assignments(
                self.register_editor.toPlainText()
            )

            memory = self.parse_assignments(
                self.memory_editor.toPlainText(),
                memory=True
            )

            # Build a new controller first.
            # Preserve the old simulation if
            # initialization fails.

            new_controller = SimulationController(
                architecture=(
                    self.architecture_combo.currentText()
                ),
                pipeline_config=pipeline_config,
                tomasulo_config=tomasulo_config,
                cache_config=cache_config,
                simulator_config=simulator_config
            )

            state = new_controller.load_program(
                self.program_editor.toPlainText(),
                initial_registers=registers,
                initial_memory=memory
            )

            self.controller = new_controller

            self.refresh(state)

            self.statusBar().showMessage(
                "Program loaded successfully. "
                "Press Next Cycle or Run All."
            )

        except Exception as error:

            self.refresh(
                self.controller.get_state()
            )

            self.show_error(error)

    # =====================================
    # ARCHITECTURE SELECTION
    # =====================================

    def change_architecture(self, architecture):

        self.timer.stop()

        try:

            state = (
                self.controller.select_architecture(
                    architecture
                )
            )

            self.refresh(state)

            self.statusBar().showMessage(
                f"Selected architecture: {architecture}"
            )

        except Exception as error:

            self.architecture_combo.blockSignals(True)

            self.architecture_combo.setCurrentText(
                self.controller.architecture.value
            )

            self.architecture_combo.blockSignals(False)

            self.refresh(
                self.controller.get_state()
            )

            self.show_error(error)

    # =====================================
    # SINGLE-CYCLE NAVIGATION
    # =====================================

    def next_cycle(self):

        try:

            state = self.controller.step()

            self.refresh(state)

            if state["finished"]:

                self.statusBar().showMessage(
                    "Simulation completed"
                )

        except Exception as error:

            self.pause_simulation()

            self.show_error(error)

    def previous_cycle(self):

        self.timer.stop()

        try:

            self.refresh(
                self.controller.previous_cycle()
            )

        except Exception as error:

            self.show_error(error)

    def navigate_cycle(self, cycle):

        if not self.controller.loaded:
            return

        self.timer.stop()

        try:

            self.refresh(
                self.controller.go_to_cycle(cycle)
            )

        except Exception as error:

            self.show_error(error)

    # =====================================
    # AUTOMATIC SIMULATION
    # =====================================

    def run_simulation(self):

        if not self.controller.loaded:
            return

        if self.controller.is_finished():
            return

        self.timer.start(
            self.speed.value()
        )

        self.update_buttons()

        self.statusBar().showMessage(
            "Simulation running..."
        )

    def auto_step(self):

        try:

            state = self.controller.step()

            if state["finished"]:

                self.timer.stop()

                self.statusBar().showMessage(
                    "Simulation completed"
                )

            self.refresh(state)

        except Exception as error:

            self.timer.stop()

            self.update_buttons()

            self.show_error(error)

    def pause_simulation(self):

        self.timer.stop()

        self.update_buttons()

        self.statusBar().showMessage(
            "Simulation paused"
        )

    def change_speed(self, delay):

        if self.timer.isActive():

            self.timer.setInterval(delay)

    def reset_simulation(self):

        self.timer.stop()

        try:

            self.refresh(
                self.controller.reset()
            )

            self.statusBar().showMessage(
                "Simulation reset to cycle 0"
            )

        except Exception as error:

            self.show_error(error)

    # =====================================
    # GUI REFRESH
    # =====================================

    def refresh(self, state):

        cycle = state.get("cycle", 0)

        self.cycle_label.setText(
            f"Cycle: {cycle}"
        )

        architecture = state.get(
            "architecture",
            Architecture.PIPELINE.value
        )

        is_tomasulo = (
            architecture
            == Architecture.TOMASULO.value
        )

        self.tomasulo_group.setVisible(
            is_tomasulo
        )

        if is_tomasulo:

            self.view_stack.setCurrentWidget(
                self.tomasulo_view
            )

            self.tomasulo_view.update_state(
                state
            )

        else:

            self.view_stack.setCurrentWidget(
                self.pipeline_view
            )

            self.pipeline_view.update_state(
                state
            )

        self.hardware_view.update_state(
            state
        )

        self.update_statistics(
            state.get("statistics", {})
        )

        self.update_event_log()

        self.cycle_slider.blockSignals(True)

        self.cycle_slider.setRange(
            0,
            state.get("last_recorded_cycle", 0)
        )

        self.cycle_slider.setValue(cycle)

        self.cycle_slider.blockSignals(False)

        self.update_buttons()

    def update_statistics(self, stats):

        for key, label in self.stat_labels.items():

            value = stats.get(key, 0)

            if key in (
                "cache_hit_rate",
                "branch_accuracy"
            ):

                label.setText(
                    f"{value:.2f}%"
                )

            elif key in ("cpi", "ipc"):

                label.setText(
                    f"{value:.3f}"
                )

            else:

                label.setText(
                    str(value)
                )

    def update_event_log(self):

        engine = self.controller.engine

        if engine is None:

            self.event_log.clear()

            return

        events = engine.event_history

        lines = [
            f"Cycle {event['cycle']}: "
            f"{event['message']}"
            for event in events[-500:]
        ]

        self.event_log.setPlainText(
            "\n".join(lines)
        )

        scrollbar = (
            self.event_log.verticalScrollBar()
        )

        scrollbar.setValue(
            scrollbar.maximum()
        )

    def update_buttons(self):

        loaded = self.controller.loaded

        running = self.timer.isActive()

        self.previous_button.setEnabled(
            loaded
            and not running
            and self.controller.can_go_previous
        )

        self.next_button.setEnabled(
            loaded
            and not running
            and self.controller.can_go_next
        )

        self.run_button.setEnabled(
            loaded
            and not running
            and self.controller.can_go_next
        )

        self.pause_button.setEnabled(
            running
        )

        self.reset_button.setEnabled(
            loaded
        )

        self.load_button.setEnabled(
            not running
        )

        self.cycle_slider.setEnabled(
            loaded and not running
        )

        self.architecture_combo.setEnabled(
            not running
        )

    def show_error(self, error):

        QMessageBox.critical(
            self,
            "Simulation Error",
            str(error)
        )
