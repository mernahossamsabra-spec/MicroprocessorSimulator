
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QGroupBox,
    QSplitter,
    QHeaderView
)

from PySide6.QtCore import Qt

from gui.styles import (
    create_table,
    populate_table,
    set_cell,
    stage_color
)


class PipelineView(QWidget):

    def __init__(self):

        super().__init__()

        layout = QVBoxLayout(self)

        title = QLabel(
            "Regular Pipeline — Instruction Timing"
        )

        title.setStyleSheet(
            "font-size: 19px; font-weight: bold;"
        )

        layout.addWidget(title)

        legend = QLabel(
            "F: Fetch | D: Decode | EX: Execute | "
            "MEM: Memory | WB: Write Back | "
            "s: Stall | FL: Flushed"
        )

        legend.setWordWrap(True)

        layout.addWidget(legend)

        splitter = QSplitter(
            Qt.Orientation.Vertical
        )

        # Timing sequence table

        self.timing_table = create_table()

        self.timing_table.horizontalHeader().setStretchLastSection(
            False
        )

        splitter.addWidget(self.timing_table)

        # Current pipeline stages

        stages_group = QGroupBox(
            "Current Pipeline Stages"
        )

        stages_layout = QVBoxLayout(stages_group)

        self.stages_table = create_table([
            "ID",
            "Instruction",
            "Next Stage",
            "Stage This Cycle"
        ])

        stages_layout.addWidget(
            self.stages_table
        )

        splitter.addWidget(stages_group)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)

        layout.addWidget(splitter)

    def update_state(self, state):

        cycle = state.get("cycle", 0)

        instructions = state.get(
            "instruction_status", []
        )

        headers = [
            "Instruction"
        ] + [
            str(c)
            for c in range(1, cycle + 1)
        ]

        self.timing_table.setUpdatesEnabled(False)

        try:

            self.timing_table.clearContents()

            self.timing_table.setColumnCount(
                len(headers)
            )

            self.timing_table.setHorizontalHeaderLabels(
                headers
            )

            self.timing_table.setRowCount(
                len(instructions)
            )

            for row, instruction in enumerate(
                instructions
            ):

                name = (
                    f"I{instruction['id']}: "
                    f"{instruction['instruction']}"
                )

                if instruction["status"] == "FLUSHED":
                    name += " [FLUSHED]"

                set_cell(
                    self.timing_table,
                    row,
                    0,
                    name
                )

                for c, stage in instruction[
                    "timing"
                ].items():

                    if c > cycle:
                        continue

                    reason = instruction[
                        "stall_reasons"
                    ].get(c)

                    set_cell(
                        self.timing_table,
                        row,
                        c,
                        stage,
                        background=stage_color(stage),
                        tooltip=reason
                    )

            header = (
                self.timing_table.horizontalHeader()
            )

            header.setSectionResizeMode(
                QHeaderView.ResizeMode.Fixed
            )

            header.setSectionResizeMode(
                0,
                QHeaderView.ResizeMode.ResizeToContents
            )

            header.setDefaultSectionSize(52)

        finally:

            self.timing_table.setUpdatesEnabled(True)

        # Display current instruction stages.

        rows = []

        for entry in state.get(
            "pipeline_stages", []
        ):

            rows.append([
                entry["id"],
                entry["instruction"],
                entry["stage"],
                entry["current_cycle_stage"]
            ])

        populate_table(
            self.stages_table,
            [
                "ID",
                "Instruction",
                "Next Stage",
                "Stage This Cycle"
            ],
            rows
        )
