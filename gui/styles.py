
from PySide6.QtWidgets import (
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView
)

from PySide6.QtGui import QColor
from PySide6.QtCore import Qt


COLORS = {
    "fetch": "#334155",
    "decode": "#6D28D9",
    "execute": "#1D4ED8",
    "memory": "#0F766E",
    "write": "#15803D",
    "stall": "#991B1B",
    "wait": "#92400E",
    "address": "#7C3AED",
    "inactive": "#64748B"
}


STYLE_SHEET = """
QWidget {
    background-color: #0F172A;
    color: #E2E8F0;
    font-family: Segoe UI;
    font-size: 13px;
}

QMainWindow {
    background-color: #0F172A;
}

QGroupBox {
    border: 1px solid #334155;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px;
    font-weight: bold;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #93C5FD;
}

QPushButton {
    background-color: #1D4ED8;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 8px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #2563EB;
}

QPushButton:pressed {
    background-color: #1E40AF;
}

QPushButton:disabled {
    background-color: #334155;
    color: #64748B;
}

QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #111827;
    border: 1px solid #334155;
    border-radius: 5px;
    padding: 6px;
    selection-background-color: #2563EB;
}

QPlainTextEdit {
    font-family: Consolas;
}

QTableWidget {
    background-color: #111827;
    alternate-background-color: #1E293B;
    gridline-color: #334155;
    border: 1px solid #334155;
    border-radius: 5px;
}

QTableWidget::item {
    padding: 4px;
}

QTableWidget::item:selected {
    background-color: #1D4ED8;
}

QHeaderView::section {
    background-color: #1E293B;
    color: #93C5FD;
    border: none;
    padding: 8px;
    font-weight: bold;
}

QTabWidget::pane {
    border: 1px solid #334155;
}

QTabBar::tab {
    background-color: #1E293B;
    padding: 9px 15px;
    margin-right: 3px;
}

QTabBar::tab:selected {
    background-color: #1D4ED8;
    color: white;
}

QSlider::groove:horizontal {
    background: #334155;
    height: 6px;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #60A5FA;
    width: 15px;
    margin: -5px 0;
    border-radius: 7px;
}

QStatusBar {
    background-color: #1E293B;
}
"""


def create_table(headers=None):

    table = QTableWidget()

    table.setAlternatingRowColors(True)

    table.setEditTriggers(
        QAbstractItemView.EditTrigger.NoEditTriggers
    )

    table.setSelectionMode(
        QAbstractItemView.SelectionMode.SingleSelection
    )

    table.verticalHeader().setVisible(False)

    table.horizontalHeader().setSectionResizeMode(
        QHeaderView.ResizeMode.ResizeToContents
    )

    table.horizontalHeader().setStretchLastSection(True)

    if headers:
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)

    return table


def display_value(value):

    if value is None:
        return "-"

    if isinstance(value, bool):
        return "Yes" if value else "No"

    return str(value)


def set_cell(
    table,
    row,
    column,
    value,
    background=None,
    foreground=None,
    tooltip=None
):

    item = QTableWidgetItem(
        display_value(value)
    )

    item.setTextAlignment(
        Qt.AlignmentFlag.AlignCenter
    )

    if background:
        item.setBackground(QColor(background))

    if foreground:
        item.setForeground(QColor(foreground))

    if tooltip:
        item.setToolTip(tooltip)

    table.setItem(row, column, item)

    return item


def populate_table(table, headers, rows):

    table.setUpdatesEnabled(False)

    try:

        table.clearContents()

        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)

        table.setRowCount(len(rows))

        for row_index, row in enumerate(rows):

            for column_index, value in enumerate(row):

                set_cell(
                    table,
                    row_index,
                    column_index,
                    value
                )

    finally:

        table.setUpdatesEnabled(True)


def stage_color(stage):

    if stage in ("F", "IF", "ISSUE"):
        return COLORS["fetch"]

    if stage in ("D", "ID"):
        return COLORS["decode"]

    if stage in ("WB", "W"):
        return COLORS["write"]

    if stage in ("MEM",):
        return COLORS["memory"]

    if stage in ("s", "FL"):
        return COLORS["stall"]

    if stage == "WAIT":
        return COLORS["wait"]

    if stage in ("ADDR", "BUFFER"):
        return COLORS["address"]

    if stage:
        return COLORS["execute"]

    return None
