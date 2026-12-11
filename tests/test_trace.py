import os
from pathlib import Path

import pytest

from core.simulator import SimulationController
from core.trace import split_instruction, trace_instruction


SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def run_to(architecture, cycle):

    controller = SimulationController(architecture=architecture)

    state = controller.load_program(
        (SAMPLES / "01_spec_example.txt").read_text(encoding="utf-8"),
        initial_registers={"F4": 2.0, "F6": 1.0}
    )

    for _ in range(cycle):
        state = controller.step()

    return state


def texts(items):

    return [item.text for item in items]


def test_split_instruction():

    assert split_instruction("L.D F0, 0(R1)") == ("L.D", "F0", ["R1"])
    assert split_instruction("S.D F2, 0(R1)") == ("S.D", None, ["F2", "R1"])
    assert split_instruction("MUL.D F2, F0, F4") == ("MUL.D", "F2", ["F0", "F4"])
    assert split_instruction("BNE R1, R2, LOOP") == ("BNE", None, ["R1", "R2"])
    assert split_instruction("LOOP: ADDI R1, R1, #8") == ("ADDI", "R1", ["R1"])


def test_unknown_or_not_issued_instruction_is_empty():

    assert trace_instruction(run_to("Tomasulo", 0), 3) == []
    assert trace_instruction(run_to("Tomasulo", 5), 99) == []


def test_tomasulo_load_waiting_on_cache():

    items = trace_instruction(run_to("Tomasulo", 5), 3)

    assert texts(items) == [
        "I3 L.D F0, 0(R1): MEMORY",
        "Held in L1",
        "Destination F0: Qi = L1 (waits for this instruction)",
        "Source R1: register now 0",
        "Memory bytes 0-7",
        "Cache miss in progress, 10 cycle(s) left",
    ]

    targets = [(item.target, item.row) for item in items]

    assert targets == [
        ("instruction_status", 2),
        ("load_buffers", 0),
        ("registers_floating", 0),
        ("registers_integer", 1),
        ("memory", 0),
        ("cache_requests", 0),
    ]
    assert items[4].span == 8


def test_tomasulo_waiting_instruction_points_at_its_producer():

    state = run_to("Tomasulo", 10)
    items = trace_instruction(state, 5)

    assert "Held in A1" in texts(items)

    wait = next(item for item in items if item.text.startswith("Waits for"))

    assert wait.text == "Waits for Qj = M1"
    assert wait.target == "reservation_stations"
    assert state["reservation_stations"][wait.row]["name"] == "M1"


def test_tomasulo_cdb_and_cache_line():

    assert "Result ready, waiting for the CDB" in texts(
        trace_instruction(run_to("Tomasulo", 15), 3)
    )

    items = trace_instruction(run_to("Tomasulo", 16), 3)

    assert "On the CDB this cycle: L1 = 4" in texts(items)
    assert "Was in L1 (now free)" in texts(items)
    assert "Cache line 0 (bytes 0-15)" in texts(items)


def test_store_does_not_claim_a_load_cache_request():

    items = trace_instruction(run_to("Tomasulo", 14), 6)

    assert "Held in S1" in texts(items)
    assert "Memory bytes 0-7" in texts(items)
    assert not any(item.target == "cache_requests" for item in items)


def test_pipeline_trace_selects_the_cycle_column():

    items = trace_instruction(run_to("Regular Pipeline", 8), 3)

    assert items[0].text == "I3 L.D F0, 0(R1): stage MEM this cycle"
    assert (items[0].target, items[0].row, items[0].column) == (
        "pipeline_timing", 2, 8
    )
    assert "Memory bytes 0-7" in texts(items)
    assert "Cache miss in progress, 8 cycle(s) left" in texts(items)


def test_gui_trace_follows_cycles_and_clears():

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets")
    app = widgets.QApplication.instance() or widgets.QApplication([])

    from gui.main_window import MainWindow

    window = MainWindow()
    window.architecture_combo.setCurrentText("Tomasulo")
    window.program_editor.setPlainText(
        (SAMPLES / "01_spec_example.txt").read_text(encoding="utf-8")
    )
    window.register_editor.setPlainText("F4=2.0\nF6=1.0")
    window.start_simulation()

    for _ in range(5):
        window.next_cycle()

    window.start_trace(2)

    assert window.trace_uid == 3
    assert window.changes_title.text() == "Trace of I3 at cycle 5 (6)"
    assert window.clear_trace_button.isVisible() or not window.isVisible()
    assert window.tomasulo_view.load_table.selectionModel().isRowSelected(0)
    assert window.hardware_view.floating_table.selectionModel().isRowSelected(0)

    window.next_cycle()
    assert window.changes_title.text().startswith("Trace of I3 at cycle 6")

    window.previous_cycle()
    window.previous_cycle()
    assert window.changes_title.text().startswith("Trace of I3 at cycle 4")

    window.clear_trace()
    assert window.trace_uid is None
    assert window.changes_title.text().startswith("What changed")

    window.close()
    app.processEvents()


def test_gui_sidebar_split_and_toggle():

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets")
    app = widgets.QApplication.instance() or widgets.QApplication([])

    from gui.main_window import MainWindow

    window = MainWindow()
    window.resize(1920, 1040)
    window.show()
    app.processEvents()

    window.architecture_combo.setCurrentText("Tomasulo")
    window.program_editor.setPlainText(
        (SAMPLES / "01_spec_example.txt").read_text(encoding="utf-8")
    )
    window.start_simulation()
    app.processEvents()

    # The change list keeps most of the sidebar after a program is loaded.
    assert window.changes_list.height() >= 300
    assert window.nav_list.height() <= window.sidebar.height() * 0.45

    width = window.scroll.width()
    window.toggle_sidebar()
    app.processEvents()
    assert not window.sidebar.isVisible()
    assert window.sidebar_button.text() == "Show sidebar"
    assert window.scroll.width() > width

    window.toggle_sidebar()
    app.processEvents()
    assert window.sidebar.isVisible()

    window.close()
    app.processEvents()
