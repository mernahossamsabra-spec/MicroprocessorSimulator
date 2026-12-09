
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTabWidget,
    QLabel,
    QSpinBox,
    QGroupBox
)

from gui.styles import (
    create_table,
    populate_table,
    set_cell
)


class HardwareView(QWidget):

    def __init__(self):

        super().__init__()

        layout = QVBoxLayout(self)

        self.tabs = QTabWidget()

        # Integer registers

        self.integer_table = create_table()

        self.tabs.addTab(
            self.integer_table,
            "Integer Registers"
        )

        # Floating-point registers

        self.floating_table = create_table()

        self.tabs.addTab(
            self.floating_table,
            "FP Registers"
        )

        # Cache

        cache_widget = QWidget()

        cache_layout = QVBoxLayout(
            cache_widget
        )

        self.cache_statistics = QLabel(
            "Hits: 0 | Misses: 0"
        )

        cache_layout.addWidget(
            self.cache_statistics
        )

        self.cache_table = create_table()

        cache_layout.addWidget(
            self.cache_table
        )

        cache_layout.addWidget(
            QLabel("Pending Memory Requests")
        )

        self.request_table = create_table()

        cache_layout.addWidget(
            self.request_table
        )

        self.tabs.addTab(
            cache_widget,
            "Cache"
        )

        # Main memory

        memory_widget = QWidget()

        memory_layout = QVBoxLayout(
            memory_widget
        )

        memory_controls = QHBoxLayout()

        memory_controls.addWidget(
            QLabel("Starting address:")
        )

        self.memory_start = QSpinBox()

        self.memory_start.setRange(
            0, 1000000
        )

        self.memory_start.setValue(0)

        memory_controls.addWidget(
            self.memory_start
        )

        memory_controls.addWidget(
            QLabel("Rows:")
        )

        self.memory_count = QSpinBox()

        self.memory_count.setRange(
            8, 1024
        )

        self.memory_count.setValue(64)

        memory_controls.addWidget(
            self.memory_count
        )

        memory_controls.addStretch()

        memory_layout.addLayout(
            memory_controls
        )

        self.memory_table = create_table()

        memory_layout.addWidget(
            self.memory_table
        )

        self.tabs.addTab(
            memory_widget,
            "Main Memory"
        )

        # Branch predictor

        predictor_widget = QWidget()

        predictor_layout = QVBoxLayout(
            predictor_widget
        )

        self.predictor_bits = QLabel("11")

        self.predictor_bits.setStyleSheet(
            "font-size: 38px;"
            "font-weight: bold;"
            "color: #60A5FA;"
        )

        predictor_layout.addWidget(
            self.predictor_bits
        )

        self.predictor_name = QLabel(
            "Strongly Taken"
        )

        predictor_layout.addWidget(
            self.predictor_name
        )

        self.predictor_table = create_table()

        predictor_layout.addWidget(
            self.predictor_table
        )

        predictor_layout.addWidget(
            QLabel("2-bit State Diagram")
        )

        state_layout = QHBoxLayout()

        self.state_labels = []

        for bits, name in [
            ("00", "Strong NT"),
            ("01", "Weak NT"),
            ("10", "Weak T"),
            ("11", "Strong T")
        ]:

            label = QLabel(
                f"{bits}\n{name}"
            )

            label.setStyleSheet(
                "background: #1E293B;"
                "padding: 10px;"
                "border-radius: 6px;"
            )

            state_layout.addWidget(label)

            self.state_labels.append(label)

        predictor_layout.addLayout(
            state_layout
        )

        predictor_layout.addWidget(
            QLabel(
                "Taken: increment → | "
                "Not Taken: decrement ←"
            )
        )

        self.tabs.addTab(
            predictor_widget,
            "Branch Predictor"
        )

        layout.addWidget(self.tabs)

        self.current_memory = {}

        self.memory_start.valueChanged.connect(
            self.refresh_memory
        )

        self.memory_count.valueChanged.connect(
            self.refresh_memory
        )

    # =====================================
    # UPDATE ALL HARDWARE
    # =====================================

    def update_state(self, state):

        self.update_registers(
            state.get("registers", {})
        )

        self.update_cache(
            state.get("cache", {})
        )

        self.current_memory = (
            state.get("memory", {})
        )

        self.refresh_memory()

        self.update_predictor(
            state.get("branch_predictor", {})
        )

    # =====================================
    # REGISTER FILE
    # =====================================

    def update_registers(self, registers):

        tags = registers.get(
            "tags", {}
        )

        for register_type, table in [
            ("integer", self.integer_table),
            ("floating", self.floating_table)
        ]:

            rows = []

            for register, value in (
                registers.get(
                    register_type, {}
                ).items()
            ):

                tag = tags.get(register)

                rows.append([
                    register,
                    value,
                    tag,
                    "Waiting" if tag else "Ready"
                ])

            populate_table(
                table,
                [
                    "Register",
                    "Value",
                    "Qi",
                    "Status"
                ],
                rows
            )

            for row, values in enumerate(rows):

                if values[2] is not None:

                    set_cell(
                        table,
                        row,
                        2,
                        values[2],
                        background="#92400E"
                    )

                    set_cell(
                        table,
                        row,
                        1,
                        values[1],
                        foreground="#94A3B8",
                        tooltip=(
                            "Previous register value. "
                            "New result is pending."
                        )
                    )

    # =====================================
    # CACHE
    # =====================================

    def update_cache(self, cache):

        hits = cache.get("hits", 0)

        misses = cache.get("misses", 0)

        rate = cache.get("hit_rate", 0.0)

        self.cache_statistics.setText(
            f"Hits: {hits}   |   "
            f"Misses: {misses}   |   "
            f"Hit rate: {rate:.2f}%"
        )

        rows = []

        for line in cache.get("lines", []):

            rows.append([
                line["index"],
                int(line["valid"]),
                line["tag"],
                line["block_number"],
                ", ".join(
                    str(value)
                    for value in line["data"]
                )
            ])

        populate_table(
            self.cache_table,
            [
                "Index",
                "Valid",
                "Tag",
                "Block",
                "Data"
            ],
            rows
        )

        for row, values in enumerate(rows):

            if values[1]:

                set_cell(
                    self.cache_table,
                    row,
                    1,
                    1,
                    background="#15803D"
                )

        request_rows = []

        for request in cache.get(
            "pending_requests", []
        ):

            request_rows.append([
                request["request_id"],
                request["operation"],
                request["address"],
                request["block_number"],
                request["remaining_cycles"],
                request["hit"]
            ])

        populate_table(
            self.request_table,
            [
                "ID",
                "Operation",
                "Address",
                "Block",
                "Remaining Cycles",
                "Hit"
            ],
            request_rows
        )

    # =====================================
    # MAIN MEMORY
    # =====================================

    def refresh_memory(self, *_):

        start = self.memory_start.value()

        count = self.memory_count.value()

        rows = []

        for address in range(
            start, start + count
        ):

            if address not in self.current_memory:
                continue

            rows.append([
                address,
                hex(address),
                self.current_memory[address]
            ])

        populate_table(
            self.memory_table,
            [
                "Address (Decimal)",
                "Address (Hex)",
                "Value"
            ],
            rows
        )

    # =====================================
    # BRANCH PREDICTOR
    # =====================================

    def update_predictor(self, predictor):

        bits = predictor.get(
            "bits", "11"
        )

        self.predictor_bits.setText(bits)

        self.predictor_name.setText(
            predictor.get(
                "state", "Strongly Taken"
            )
        )

        rows = [
            [
                "Next prediction",
                predictor.get("prediction", "-")
            ],
            [
                "Total predictions",
                predictor.get(
                    "total_predictions", 0
                )
            ],
            [
                "Correct predictions",
                predictor.get(
                    "correct_predictions", 0
                )
            ],
            [
                "Incorrect predictions",
                predictor.get(
                    "incorrect_predictions", 0
                )
            ],
            [
                "Accuracy",
                f"{predictor.get('accuracy', 0):.2f}%"
            ]
        ]

        populate_table(
            self.predictor_table,
            ["Metric", "Value"],
            rows
        )

        current = int(bits, 2)

        for index, label in enumerate(
            self.state_labels
        ):

            if index == current:

                label.setStyleSheet(
                    "background: #1D4ED8;"
                    "border: 2px solid #60A5FA;"
                    "padding: 10px;"
                    "border-radius: 6px;"
                    "font-weight: bold;"
                )

            else:

                label.setStyleSheet(
                    "background: #1E293B;"
                    "padding: 10px;"
                    "border-radius: 6px;"
                )
