from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel
from gui.styles import create_table,make_section,populate_table,update_timeline

class PipelineView(QWidget):
    def __init__(self):
        super().__init__(); layout=QVBoxLayout(self); layout.setSpacing(24); layout.setContentsMargins(0,0,0,0)
        legend=QLabel('F: Fetch | D: Decode | EX: Execute | A1...: ADD/SUB | M1...: MUL | D1...: DIV | MEM: Memory | WB: Write Back | s: Stall | FL: Flushed'); legend.setWordWrap(True); layout.addWidget(legend)
        self.timing_table=create_table(); timing=make_section('Regular Pipeline - Instruction Timing',self.timing_table); layout.addWidget(timing)
        self.stages_table=create_table(); stages=make_section('Current Pipeline Stages',self.stages_table); layout.addWidget(stages)
        self.sections=[('Instruction Timing',timing),('Pipeline Stages',stages)]
    def update_state(self,state):
        update_timeline(self.timing_table,state)
        keys=['id','instruction','stage','current_cycle_stage']
        populate_table(self.stages_table,['ID','Instruction','Next Stage','Stage This Cycle'],[[e.get(k) for k in keys] for e in state.get('pipeline_stages',[])])
