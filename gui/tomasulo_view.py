
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QTabWidget,
    QSplitter,
    QHeaderView
)

from PySide6.QtCore import Qt

from gui.styles import (
    create_table,
    populate_table,
    set_cell,
    stage_color,
    COLORS
)


class TomasuloView(QWidget):

    def __init__(self):

        super().__init__()

        layout = QVBoxLayout(self)

        title = QLabel(
            "Tomasulo — Dynamic Scheduling"
        )

        title.setStyleSheet(
            "font-size: 19px; font-weight: bold;"
        )

        layout.addWidget(title)

        splitter = QSplitter(
            Qt.Orientation.Vertical
        )

        # Instruction status

        self.instruction_table = create_table()

        splitter.addWidget(
            self.instruction_table
        )

        # Detailed hardware tabs

        self.tabs = QTabWidget()

        self.reservation_table = create_table()

        self.tabs.addTab(
            self.reservation_table,
            "Reservation Stations"
        )

        self.load_table = create_table()

        self.tabs.addTab(
            self.load_table,
            "Load Buffers"
        )

        self.store_table = create_table()

        self.tabs.addTab(
            self.store_table,
            "Store Buffers"
        )

        self.address_table = create_table()

        self.tabs.addTab(
            self.address_table,
            "Address Unit"
        )

        self.cdb_table = create_table()

        self.tabs.addTab(
            self.cdb_table,
            "CDB"
        )

        self.timeline = create_table()

        self.tabs.addTab(
            self.timeline,
            "Cycle Timeline"
        )

        splitter.addWidget(self.tabs)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        layout.addWidget(splitter)

        self.note = QLabel(
            "Busy = 0: remaining station fields "
            "are inactive. A non-empty Q field "
            "makes the corresponding V field invalid."
        )

        self.note.setWordWrap(True)

        self.note.setStyleSheet(
            "color: #94A3B8;"
        )

        layout.addWidget(self.note)

        self.address_status = QLabel(
            "Address unit: idle"
        )

        self.address_status.setWordWrap(True)

        layout.addWidget(self.address_status)

    def update_state(self, state):

        self.update_instructions(state)

        self.update_reservation_stations(state)

        self.update_load_buffers(state)

        self.update_store_buffers(state)

        self.update_address_unit(state)

        self.update_cdb(state)

        self.update_timeline(state)

    # =====================================
    # INSTRUCTION STATUS
    # =====================================

    def update_instructions(self, state):

        headers = [
            "ID",
            "Instruction",
            "RS",
            "Issue",
            "Addr Start",
            "Addr End",
            "Buffer",
            "EX Start",
            "EX End",
            "Write",
            "Status"
        ]

        rows = []

        for entry in state.get(
            "instruction_status", []
        ):

            rows.append([
                entry["id"],
                entry["instruction"],
                entry["station"],
                entry["issue"],
                entry["address_start"],
                entry["address_end"],
                entry["buffer_cycle"],
                entry["execution_start"],
                entry["execution_end"],
                entry["write_result"],
                entry["status"]
            ])

        populate_table(
            self.instruction_table,
            headers,
            rows
        )

    # =====================================
    # RESERVATION STATIONS
    # =====================================

    def update_reservation_stations(self, state):

        headers = [
            "Name",
            "Busy",
            "Op",
            "Vj",
            "Vk",
            "Qj",
            "Qk",
            "A",
            "Remaining"
        ]

        stations = state.get(
            "reservation_stations", []
        )

        rows = []

        for station in stations:

            rows.append([
                station["name"],
                station["busy"],
                station["op"],
                station["Vj"],
                station["Vk"],
                station["Qj"],
                station["Qk"],
                station["A"],
                station["remaining_cycles"]
            ])

        populate_table(
            self.reservation_table,
            headers,
            rows
        )

        for row, station in enumerate(stations):

            # Inactive fields are shown in gray.

            if not station["busy"]:

                for column in range(
                    2, len(headers)
                ):

                    set_cell(
                        self.reservation_table,
                        row,
                        column,
                        rows[row][column],
                        foreground=COLORS["inactive"],
                        tooltip="Inactive / dirty field"
                    )

                continue

            set_cell(
                self.reservation_table,
                row,
                1,
                1,
                background="#15803D"
            )

            # Vj is invalid while Qj is present.

            if station["Qj"] is not None:

                set_cell(
                    self.reservation_table,
                    row,
                    3,
                    station["Vj"],
                    foreground="#FBBF24",
                    tooltip="Dirty operand: waiting for Qj"
                )

            # Vk is invalid while Qk is present.

            if station["Qk"] is not None:

                set_cell(
                    self.reservation_table,
                    row,
                    4,
                    station["Vk"],
                    foreground="#FBBF24",
                    tooltip="Dirty operand: waiting for Qk"
                )

    # =====================================
    # LOAD BUFFERS
    # =====================================

    def update_load_buffers(self, state):

        headers = [
            "Name",
            "Busy",
            "A",
            "Destination",
            "Result",
            "Request ID",
            "Latency",
            "Hit",
            "Completed"
        ]

        rows = []

        for buffer in state.get(
            "load_buffers", []
        ):

            rows.append([
                buffer["name"],
                buffer["busy"],
                buffer["A"],
                buffer["destination"],
                buffer["result"],
                buffer["memory_request_id"],
                buffer["memory_latency"],
                buffer["cache_hit"],
                buffer["completed"]
            ])

        populate_table(
            self.load_table,
            headers,
            rows
        )

        self.color_inactive(
            self.load_table,
            rows
        )

    # =====================================
    # STORE BUFFERS
    # =====================================

    def update_store_buffers(self, state):

        headers = [
            "Name",
            "Busy",
            "A",
            "V",
            "Q",
            "Request ID",
            "Latency",
            "Hit",
            "Completed"
        ]

        rows = []

        for buffer in state.get(
            "store_buffers", []
        ):

            rows.append([
                buffer["name"],
                buffer["busy"],
                buffer["A"],
                buffer["V"],
                buffer["Q"],
                buffer["memory_request_id"],
                buffer["memory_latency"],
                buffer["cache_hit"],
                buffer["completed"]
            ])

        populate_table(
            self.store_table,
            headers,
            rows
        )

        self.color_inactive(
            self.store_table,
            rows
        )

        for row, values in enumerate(rows):

            if values[1] and values[4] is not None:

                set_cell(
                    self.store_table,
                    row,
                    3,
                    values[3],
                    foreground="#FBBF24",
                    tooltip="Dirty value: waiting for Q"
                )

    @staticmethod
    def color_inactive(table, rows):

        for row, values in enumerate(rows):

            if values[1]:

                set_cell(
                    table,
                    row,
                    1,
                    1,
                    background="#15803D"
                )

            else:

                for column in range(2, len(values)):

                    set_cell(
                        table,
                        row,
                        column,
                        values[column],
                        foreground=COLORS["inactive"],
                        tooltip="Inactive / dirty field"
                    )

    # =====================================
    # ADDRESS UNIT
    # =====================================

    def update_address_unit(self, state):

        unit = state.get(
            "address_unit", {}
        )

        headers = [
            "ID",
            "Instruction",
            "Base Value",
            "Base Tag",
            "Store Value",
            "Store Tag",
            "Address",
            "Remaining",
            "Calculated"
        ]

        rows = []

        for request in unit.get("queue", []):

            rows.append([
                request["instruction_id"],
                request["instruction"],
                request["base_value"],
                request["base_tag"],
                request["store_value"],
                request["store_tag"],
                request["address"],
                request["remaining_cycles"],
                request["calculated"]
            ])

        populate_table(
            self.address_table,
            headers,
            rows
        )

        reason = unit.get("stall_reason")

        if reason:

            self.address_status.setText(
                f"Address unit: {reason}"
            )

            self.address_status.setStyleSheet(
                "color: #FBBF24;"
            )

        else:

            self.address_status.setText(
                "Address unit: "
                + ("Processing" if rows else "Idle")
            )

            self.address_status.setStyleSheet(
                "color: #94A3B8;"
            )

    # =====================================
    # COMMON DATA BUS
    # =====================================

    def update_cdb(self, state):

        bus = state.get(
            "common_data_bus", {}
        )

        headers = [
            "Tag",
            "Value",
            "Instruction ID",
            "Cycle",
            "Status"
        ]

        rows = []

        for result in bus.get(
            "broadcasts", []
        ):

            rows.append([
                result["tag"],
                result["value"],
                result["instruction_id"],
                result["cycle"],
                "Broadcast"
            ])

        for result in bus.get(
            "pending", []
        ):

            rows.append([
                result["tag"],
                result["value"],
                result["instruction_id"],
                result["ready_cycle"],
                "Pending"
            ])

        populate_table(
            self.cdb_table,
            headers,
            rows
        )

        for row, values in enumerate(rows):

            set_cell(
                self.cdb_table,
                row,
                4,
                values[4],
                background=(
                    "#15803D"
                    if values[4] == "Broadcast"
                    else "#92400E"
                )
            )

    # =====================================
    # CYCLE-BY-CYCLE TIMELINE
    # =====================================

    def update_timeline(self, state):

        cycle = state.get("cycle", 0)

        instructions = state.get(
            "instruction_status", []
        )

        self.timeline.setUpdatesEnabled(False)

        try:

            self.timeline.clearContents()

            headers = ["Instruction"] + [
                str(c)
                for c in range(1, cycle + 1)
            ]

            self.timeline.setColumnCount(
                len(headers)
            )

            self.timeline.setHorizontalHeaderLabels(
                headers
            )

            self.timeline.setRowCount(
                len(instructions)
            )

            for row, entry in enumerate(instructions):

                set_cell(
                    self.timeline,
                    row,
                    0,
                    f"I{entry['id']}: "
                    f"{entry['instruction']}"
                )

                for c, stage in entry["timing"].items():

                    if c > cycle:
                        continue

                    set_cell(
                        self.timeline,
                        row,
                        c,
                        stage,
                        background=stage_color(stage),
                        tooltip=entry[
                            "stall_reasons"
                        ].get(c)
                    )

            header = self.timeline.horizontalHeader()

            header.setStretchLastSection(False)

            header.setSectionResizeMode(
                QHeaderView.ResizeMode.Fixed
            )

            header.setSectionResizeMode(
                0,
                QHeaderView.ResizeMode.ResizeToContents
            )

            header.setDefaultSectionSize(65)

        finally:

            self.timeline.setUpdatesEnabled(True)
