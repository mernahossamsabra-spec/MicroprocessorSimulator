from pathlib import Path
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QFormLayout,QLabel,QPushButton,QComboBox,QPlainTextEdit,QSpinBox,QSlider,QGroupBox,QStackedWidget,QMessageBox,QScrollArea,QFileDialog,QSizePolicy)
from PySide6.QtCore import Qt,QTimer
from core.config import PipelineConfig,TomasuloConfig,CacheConfig,SimulatorConfig
from core.simulator import Architecture,SimulationController
from gui.pipeline_view import PipelineView
from gui.tomasulo_view import TomasuloView
from gui.hardware_view import HardwareView

class ActiveStack(QStackedWidget):
    # Ignore the inactive architecture when calculating page height.
    def sizeHint(self):
        w=self.currentWidget(); return w.sizeHint() if w else super().sizeHint()
    def minimumSizeHint(self):
        w=self.currentWidget(); return w.minimumSizeHint() if w else super().minimumSizeHint()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('Microprocessor Architecture Simulator'); self.resize(1450,900)
        self.controller=SimulationController(); self.timer=QTimer(self); self.timer.timeout.connect(self.auto_step)
        self.config_fields={}; self.stat_labels={}; self.build_ui(); self.refresh(self.controller.get_state())
    def build_ui(self):
        central=QWidget(); self.setCentralWidget(central); outer=QVBoxLayout(central); outer.setContentsMargins(20,12,20,12); outer.setSpacing(12)
        title=QLabel('MICROPROCESSOR ARCHITECTURE SIMULATOR'); title.setStyleSheet('font-size:23px; font-weight:bold; color:#93C5FD;'); outer.addWidget(title)
        # Controls stay visible while the user scrolls down to inspect hardware.
        self.build_controls(outer)
        self.scroll=QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); outer.addWidget(self.scroll,1)
        page=QWidget(); self.scroll.setWidget(page); root=QVBoxLayout(page); root.setContentsMargins(14,12,18,32); root.setSpacing(24); root.setAlignment(Qt.AlignmentFlag.AlignTop)
        root.addWidget(QLabel('CSEN 702 | Regular Pipeline & Tomasulo'))
        setup=QHBoxLayout(); setup.setSpacing(24); setup.setAlignment(Qt.AlignmentFlag.AlignTop)
        left=QWidget(); ll=QVBoxLayout(left); ll.setContentsMargins(0,0,0,0); self.build_inputs(ll); ll.addStretch()
        right=QWidget(); rl=QVBoxLayout(right); rl.setContentsMargins(0,0,0,0); rl.setSpacing(16); self.build_configuration(rl); rl.addStretch()
        setup.addWidget(left,3); setup.addWidget(right,2); root.addLayout(setup)
        self.build_statistics(root); self.build_views(root)
        self.statusBar().showMessage('Ready - Load a program to begin')
    def build_inputs(self,layout):
        g=QGroupBox('01 - Program Setup'); form=QVBoxLayout(g); form.setSpacing(12)
        self.architecture_combo=QComboBox(); self.architecture_combo.addItems([Architecture.PIPELINE.value,Architecture.TOMASULO.value]); form.addWidget(QLabel('Architecture')); form.addWidget(self.architecture_combo)
        self.program_editor=QPlainTextEdit(); self.program_editor.setMinimumHeight(280); self.program_editor.setPlaceholderText('Enter assembly instructions...'); form.addWidget(QLabel('Assembly Instructions')); form.addWidget(self.program_editor)
        row=QHBoxLayout(); op=QPushButton('Open'); save=QPushButton('Save'); op.clicked.connect(self.open_program_file); save.clicked.connect(self.save_program_file); row.addWidget(op); row.addWidget(save); form.addLayout(row)
        self.register_editor=QPlainTextEdit(); self.register_editor.setFixedHeight(165); self.register_editor.setPlaceholderText('R1=100\nF2=5.0'); form.addWidget(QLabel('Initial Registers')); form.addWidget(self.register_editor)
        self.memory_editor=QPlainTextEdit(); self.memory_editor.setFixedHeight(120); self.memory_editor.setPlaceholderText('0=5\n100=7'); form.addWidget(QLabel('Initial Memory Overrides')); form.addWidget(self.memory_editor)
        note=QLabel('One assignment per line. Unspecified memory locations contain random values from 1 to 10. Press Load Program to apply edits.'); note.setWordWrap(True); form.addWidget(note); layout.addWidget(g)
        self.architecture_combo.currentTextChanged.connect(self.change_architecture)
    def add_config_field(self,layout,key,label,default,minimum=1,maximum=1000):
        field=QSpinBox(); field.setRange(minimum,maximum); field.setValue(default); self.config_fields[key]=field; layout.addRow(label,field); return field
    def build_configuration(self,layout):
        specs=[('02 - Functional Unit Latencies',[('integer_latency','Integer',1,1,1),('add_latency','ADD / SUB',4,1,1000),('multiply_latency','MUL',7,1,1000),('divide_latency','DIV',12,1,1000)]),('Cache Configuration',[('cache_lines','Cache lines',8,1,256),('block_size','Block size',16,1,256),('hit_latency','Hit latency',1,1,1000),('miss_penalty','Miss penalty',10,0,1000)]),('Tomasulo Configuration',[('integer_stations','Integer RS',3,1,32),('add_stations','Addition RS',3,1,32),('multiply_stations','Multiply RS',2,1,32),('divide_stations','Division RS',2,1,32),('load_buffers','Load buffers',3,1,32),('store_buffers','Store buffers',3,1,32),('address_latency','Address latency',1,1,32),('cdb_count','CDB count',1,1,32)]),('General Configuration',[('memory_size','Memory size',1024,16,65536),('seed','Random seed',42,0,999999),('max_cycles','Cycle limit',10000,1,100000)])]
        for title,fields in specs:
            group=QGroupBox(title); form=QFormLayout(group); form.setSpacing(10)
            for args in fields: self.add_config_field(form,*args)
            if title=='Cache Configuration': form.addRow('Mapping',QLabel('Direct-mapped')); form.addRow('Write hit',QLabel('Write-through')); form.addRow('Write miss',QLabel('Write-allocate'))
            if title=='Tomasulo Configuration': self.tomasulo_group=group; form.addRow('Memory operations',QLabel('2 parallel')); group.hide()
            if title=='General Configuration': form.addRow('Initial predictor',QLabel('11 - Taken'))
            layout.addWidget(group)
    def build_controls(self,layout):
        g=QGroupBox('Simulation Controls'); v=QVBoxLayout(g); row=QHBoxLayout(); row.setSpacing(10)
        for attr,text,action,shortcut in [('load_button','Load Program',self.start_simulation,None),('previous_button','Previous',self.previous_cycle,'Ctrl+Left'),('next_button','Next Cycle',self.next_cycle,'Ctrl+Right'),('run_button','Run All',self.run_simulation,'Ctrl+Return'),('pause_button','Pause',self.pause_simulation,'Ctrl+P'),('reset_button','Reset',self.reset_simulation,'Ctrl+Shift+R')]:
            b=QPushButton(text); setattr(self,attr,b); b.clicked.connect(action); row.addWidget(b)
            if shortcut: b.setShortcut(shortcut)
        v.addLayout(row); nav=QHBoxLayout(); self.cycle_label=QLabel('Cycle: 0'); self.cycle_label.setStyleSheet('font-size:18px; font-weight:bold; color:#60A5FA;'); nav.addWidget(self.cycle_label)
        self.cycle_slider=QSlider(Qt.Orientation.Horizontal); self.cycle_slider.setRange(0,0); self.cycle_slider.valueChanged.connect(self.navigate_cycle); nav.addWidget(self.cycle_slider,1)
        nav.addWidget(QLabel('Delay (ms)')); self.speed=QSpinBox(); self.speed.setRange(20,2000); self.speed.setValue(150); self.speed.valueChanged.connect(self.change_speed); nav.addWidget(self.speed); v.addLayout(nav); layout.addWidget(g)
    def build_statistics(self,layout):
        g=QGroupBox('03 - Performance Statistics'); grid=QGridLayout(g); grid.setSpacing(16)
        for i,(key,name) in enumerate([('cycles','Cycles'),('instructions','Completed'),('stalls','Stalls'),('flushes','Flushes'),('cpi','CPI'),('ipc','IPC'),('cache_hits','Cache Hits'),('cache_misses','Cache Misses'),('cache_hit_rate','Hit Rate'),('branch_accuracy','Branch Accuracy')]):
            w=QWidget(); v=QVBoxLayout(w); v.setContentsMargins(6,4,6,4); v.addWidget(QLabel(name)); value=QLabel('0'); value.setStyleSheet('font-size:21px; font-weight:bold; color:#60A5FA;'); v.addWidget(value); self.stat_labels[key]=value; grid.addWidget(w,i//5,i%5)
        layout.addWidget(g)
    def build_views(self,layout):
        self.view_stack=ActiveStack(); self.view_stack.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.pipeline_view=PipelineView(); self.tomasulo_view=TomasuloView(); self.view_stack.addWidget(self.pipeline_view); self.view_stack.addWidget(self.tomasulo_view); layout.addWidget(self.view_stack)
        self.hardware_view=HardwareView(); layout.addWidget(self.hardware_view)
        g=QGroupBox('Simulation Event Log'); v=QVBoxLayout(g); self.event_log=QPlainTextEdit(); self.event_log.setReadOnly(True); self.event_log.setMinimumHeight(360); self.event_log.setMaximumBlockCount(10000); v.addWidget(self.event_log); layout.addWidget(g)
    def open_program_file(self):
        path,_=QFileDialog.getOpenFileName(self,'Open Assembly Program','','Assembly Files (*.asm *.txt);;All Files (*)')
        if path:
            try: self.program_editor.setPlainText(Path(path).read_text(encoding='utf-8'))
            except Exception as e: self.show_error(e)
    def save_program_file(self):
        path,_=QFileDialog.getSaveFileName(self,'Save Assembly Program','program.asm','Assembly Files (*.asm);;Text Files (*.txt)')
        if path:
            try: Path(path).write_text(self.program_editor.toPlainText(),encoding='utf-8')
            except Exception as e: self.show_error(e)
    @staticmethod
    def parse_number(text):
        text=text.strip()
        try: return int(text,16) if text.lower().lstrip('+-').startswith('0x') else int(text,10)
        except ValueError: return float(text)
    def parse_assignments(self,text,memory=False):
        result={}
        for line in text.splitlines():
            line=line.split('#')[0].strip()
            if not line: continue
            if '=' not in line: raise ValueError('Invalid assignment: '+line)
            key,value=line.split('=',1); key=key.strip(); key=self.parse_number(key) if memory else key.upper()
            if memory and not isinstance(key,int): raise ValueError('Memory address must be integer')
            result[key]=self.parse_number(value)
        return result
    def config_value(self,name): return self.config_fields[name].value()
    def start_simulation(self):
        self.timer.stop()
        try:
            v=self.config_value; latencies={k:v(k) for k in ('integer_latency','add_latency','multiply_latency','divide_latency')}
            pipeline=PipelineConfig(**latencies,forwarding_enabled=True)
            tomasulo=TomasuloConfig(**latencies,**{k:v(k) for k in ('integer_stations','add_stations','multiply_stations','divide_stations','load_buffers','store_buffers','address_latency','cdb_count')},max_memory_operations=2)
            cache=CacheConfig(number_of_blocks=v('cache_lines'),block_size=v('block_size'),hit_latency=v('hit_latency'),miss_penalty=v('miss_penalty'))
            sim=SimulatorConfig(memory_size=v('memory_size'),random_seed=v('seed'),initial_branch_prediction=3,max_cycles=v('max_cycles'))
            new=SimulationController(architecture=self.architecture_combo.currentText(),pipeline_config=pipeline,tomasulo_config=tomasulo,cache_config=cache,simulator_config=sim)
            state=new.load_program(self.program_editor.toPlainText(),initial_registers=self.parse_assignments(self.register_editor.toPlainText()),initial_memory=self.parse_assignments(self.memory_editor.toPlainText(),memory=True))
            self.controller=new; self.refresh(state); self.statusBar().showMessage('Program loaded successfully. Press Next Cycle or Run All.')
        except Exception as e: self.refresh(self.controller.get_state()); self.show_error(e)
    def change_architecture(self,architecture):
        self.timer.stop()
        try: self.refresh(self.controller.select_architecture(architecture)); self.statusBar().showMessage('Selected architecture: '+architecture)
        except Exception as e:
            self.architecture_combo.blockSignals(True); self.architecture_combo.setCurrentText(self.controller.architecture.value); self.architecture_combo.blockSignals(False); self.refresh(self.controller.get_state()); self.show_error(e)
    def next_cycle(self):
        try:
            state=self.controller.step(); self.refresh(state)
            if state['finished']: self.statusBar().showMessage('Simulation completed')
        except Exception as e: self.pause_simulation(); self.show_error(e)
    def previous_cycle(self):
        self.timer.stop()
        try: self.refresh(self.controller.previous_cycle())
        except Exception as e: self.show_error(e)
    def navigate_cycle(self,cycle):
        if not self.controller.loaded: return
        self.timer.stop()
        try: self.refresh(self.controller.go_to_cycle(cycle))
        except Exception as e: self.show_error(e)
    def run_simulation(self):
        if self.controller.loaded and not self.controller.is_finished(): self.timer.start(self.speed.value()); self.update_buttons(); self.statusBar().showMessage('Simulation running...')
    def auto_step(self):
        try:
            state=self.controller.step()
            if state['finished']: self.timer.stop(); self.statusBar().showMessage('Simulation completed')
            self.refresh(state)
        except Exception as e: self.timer.stop(); self.update_buttons(); self.show_error(e)
    def pause_simulation(self): self.timer.stop(); self.update_buttons(); self.statusBar().showMessage('Simulation paused')
    def change_speed(self,delay):
        if self.timer.isActive(): self.timer.setInterval(delay)
    def reset_simulation(self):
        self.timer.stop()
        try: self.refresh(self.controller.reset()); self.statusBar().showMessage('Simulation reset to cycle 0')
        except Exception as e: self.show_error(e)
    def refresh(self,state):
        cycle=state.get('cycle',0); self.cycle_label.setText(f'Cycle: {cycle}')
        is_tomasulo=state.get('architecture')==Architecture.TOMASULO.value; self.tomasulo_group.setVisible(is_tomasulo)
        view=self.tomasulo_view if is_tomasulo else self.pipeline_view; self.view_stack.setCurrentWidget(view); view.update_state(state)
        view.layout().invalidate(); view.layout().activate(); self.view_stack.setFixedHeight(max(200,view.sizeHint().height(),view.minimumSizeHint().height())+12)
        self.hardware_view.update_state(state); self.update_statistics(state.get('statistics',{})); self.update_event_log()
        self.cycle_slider.blockSignals(True); self.cycle_slider.setRange(0,state.get('last_recorded_cycle',0)); self.cycle_slider.setValue(cycle); self.cycle_slider.blockSignals(False); self.update_buttons()
    def update_statistics(self,stats):
        for key,label in self.stat_labels.items():
            value=stats.get(key,0); label.setText(f'{value:.2f}%' if key in ('cache_hit_rate','branch_accuracy') else f'{value:.3f}' if key in ('cpi','ipc') else str(value))
    def update_event_log(self):
        engine=self.controller.engine; events=engine.event_history[-500:] if engine else []
        self.event_log.setPlainText('\n'.join(f"Cycle {e['cycle']}: {e['message']}" for e in events)); bar=self.event_log.verticalScrollBar(); bar.setValue(bar.maximum())
    def update_buttons(self):
        loaded=self.controller.loaded; running=self.timer.isActive(); next_ok=loaded and not running and self.controller.can_go_next
        self.previous_button.setEnabled(loaded and not running and self.controller.can_go_previous); self.next_button.setEnabled(next_ok); self.run_button.setEnabled(next_ok); self.pause_button.setEnabled(running); self.reset_button.setEnabled(loaded); self.load_button.setEnabled(not running); self.cycle_slider.setEnabled(loaded and not running); self.architecture_combo.setEnabled(not running)
    def show_error(self,error): QMessageBox.critical(self,'Simulation Error',str(error))
