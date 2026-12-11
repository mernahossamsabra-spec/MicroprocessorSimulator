from pathlib import Path
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QFormLayout,QLabel,QPushButton,QComboBox,QPlainTextEdit,QSpinBox,QSlider,QGroupBox,QStackedWidget,QMessageBox,QScrollArea,QFileDialog,QSizePolicy,QListWidget,QListWidgetItem,QSplitter,QTableWidget,QTableWidgetSelectionRange)
from PySide6.QtCore import Qt,QTimer,QPoint
from PySide6.QtGui import QColor
from core.changes import compute_changes
from core.trace import trace_instruction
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
        self.config_fields={}; self.stat_labels={}; self.trace_uid=None; self.build_ui(); self.refresh(self.controller.get_state())
    def build_ui(self):
        central=QWidget(); self.setCentralWidget(central); outer=QVBoxLayout(central); outer.setContentsMargins(20,12,20,12); outer.setSpacing(12)
        title=QLabel('MICROPROCESSOR ARCHITECTURE SIMULATOR'); title.setStyleSheet('font-size:23px; font-weight:bold; color:#93C5FD;'); outer.addWidget(title)
        # Controls stay visible while the user scrolls down to inspect hardware.
        self.build_controls(outer)
        body=QHBoxLayout(); body.setSpacing(16); outer.addLayout(body,1); self.build_sidebar(body)
        self.scroll=QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); body.addWidget(self.scroll,1)
        page=QWidget(); self.scroll.setWidget(page); root=QVBoxLayout(page); root.setContentsMargins(14,12,18,32); root.setSpacing(24); root.setAlignment(Qt.AlignmentFlag.AlignTop)
        root.addWidget(QLabel('CSEN 702 | Regular Pipeline & Tomasulo'))
        setup=QHBoxLayout(); setup.setSpacing(24); setup.setAlignment(Qt.AlignmentFlag.AlignTop)
        left=QWidget(); ll=QVBoxLayout(left); ll.setContentsMargins(0,0,0,0); self.build_inputs(ll); ll.addStretch()
        right=QWidget(); rl=QVBoxLayout(right); rl.setContentsMargins(0,0,0,0); rl.setSpacing(16); self.build_configuration(rl); rl.addStretch()
        setup.addWidget(left,3); setup.addWidget(right,2); root.addLayout(setup)
        self.build_statistics(root); self.build_views(root)
        self.nav_targets=[('Program Setup',self.setup_group,'both'),('Configuration',self.config_group,'both'),('Statistics',self.stats_group,'both')]+[(n,w,'tomasulo') for n,w in self.tomasulo_view.sections]+[(n,w,'pipeline') for n,w in self.pipeline_view.sections]+[(n,w,'both') for n,w in self.hardware_view.sections]+[('Event Log',self.log_group,'both')]
        for name,_,_ in self.nav_targets: self.nav_list.addItem(name)
        self.fit_nav_list()
        self.change_tables={'instruction_status':self.tomasulo_view.instruction_table,'pipeline_timing':self.pipeline_view.timing_table,'reservation_stations':self.tomasulo_view.reservation_table,'load_buffers':self.tomasulo_view.load_table,'store_buffers':self.tomasulo_view.store_table,'cdb':self.tomasulo_view.cdb_table,'registers_integer':self.hardware_view.integer_table,'registers_floating':self.hardware_view.floating_table,'cache_lines':self.hardware_view.cache_table,'cache_requests':self.hardware_view.request_table,'memory':self.hardware_view.memory_table,'predictor':self.hardware_view.predictor_table,'address':self.tomasulo_view.address_table}
        # Click-to-trace: clicking an instruction row traces it.
        for table in (self.tomasulo_view.instruction_table,self.tomasulo_view.timeline,self.pipeline_view.timing_table): table.cellClicked.connect(self.start_trace)
        self.statusBar().showMessage('Ready - Load a program to begin')
    def build_sidebar(self,layout):
        # Fixed left column: section menu + what changed in the shown cycle.
        # The menu and the change list share the height through a splitter the user can drag.
        side=QSplitter(Qt.Orientation.Vertical); side.setFixedWidth(300); side.setChildrenCollapsible(False); side.setHandleWidth(10); self.sidebar=side
        top=QWidget(); t=QVBoxLayout(top); t.setContentsMargins(0,0,0,0); t.setSpacing(8)
        head=QLabel('Sections'); head.setStyleSheet('font-weight:bold; color:#93C5FD; font-size:15px;'); t.addWidget(head)
        self.nav_list=QListWidget(); self.nav_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded); self.nav_list.setMinimumHeight(90); self.nav_list.itemClicked.connect(self.navigate_section); t.addWidget(self.nav_list)
        bottom=QWidget(); v=QVBoxLayout(bottom); v.setContentsMargins(0,4,0,0); v.setSpacing(8)
        self.changes_title=QLabel('What changed'); self.changes_title.setStyleSheet('font-weight:bold; color:#93C5FD; font-size:15px;'); v.addWidget(self.changes_title)
        self.changes_hint=QLabel(); self.changes_hint.setWordWrap(True); self.changes_hint.setStyleSheet('color:#94A3B8;'); v.addWidget(self.changes_hint)
        self.clear_trace_button=QPushButton('Clear trace'); self.clear_trace_button.clicked.connect(self.clear_trace); self.clear_trace_button.setVisible(False); v.addWidget(self.clear_trace_button)
        self.changes_list=QListWidget(); self.changes_list.setWordWrap(True); self.changes_list.setMinimumHeight(200); self.changes_list.itemClicked.connect(self.navigate_change); v.addWidget(self.changes_list,1)
        side.addWidget(top); side.addWidget(bottom); side.setStretchFactor(0,0); side.setStretchFactor(1,1)
        self.current_changes=[]; layout.addWidget(side)
    @staticmethod
    def section_of(widget):
        while widget is not None and not isinstance(widget,QGroupBox): widget=widget.parentWidget()
        return widget
    def scroll_to(self,widget,offset=0,margin=16):
        page=self.scroll.widget(); page.layout().activate()
        y=widget.mapTo(page,QPoint(0,0)).y()+offset; self.scroll.verticalScrollBar().setValue(max(0,y-margin))
    def flash(self,group,ms=1600):
        if group is None: return
        group.setObjectName('flashSection'); group.setStyleSheet('QGroupBox#flashSection { border:2px solid #F59E0B; }')
        QTimer.singleShot(ms,group,lambda g=group: (g.setStyleSheet(''),g.setObjectName('')))
    def navigate_section(self,item):
        name,widget,_=self.nav_targets[self.nav_list.row(item)]; self.scroll_to(widget); self.flash(widget)
    def navigate_change(self,item):
        index=item.data(Qt.ItemDataRole.UserRole)
        if index is None or index>=len(self.current_changes): return
        change=self.current_changes[index]; table=self.change_tables.get(change.target)
        if table is None: return
        row=self.hardware_view.show_address(change.row) if change.target=='memory' else change.row
        section=self.section_of(table)
        if self.trace_uid is None and change.target in ('instruction_status','pipeline_timing') and change.row is not None:
            # An instruction in the list: trace it (same as clicking its row in the table).
            self.start_trace(change.row)
            self.scroll_to(table,table.horizontalHeader().height()+table.rowViewportPosition(change.row),margin=160); return
        if self.trace_uid is not None:
            # Keep the whole trace highlighted; just jump to this part of it.
            self.highlight_trace(); row=self.trace_rows(change)[0] if change.row is not None else None
            if row is None or not 0<=row<table.rowCount(): self.scroll_to(section); self.flash(section); return
            if change.column is not None and change.column<table.columnCount(): table.scrollToItem(table.item(row,change.column) or table.item(row,0))
            self.scroll_to(table,table.horizontalHeader().height()+table.rowViewportPosition(row),margin=160); self.flash(section); return
        for t in self.findChildren(QTableWidget): t.clearSelection()
        if row is None or not 0<=row<table.rowCount():
            self.scroll_to(section); self.flash(section); return
        if change.column is not None and change.column<table.columnCount():
            table.setRangeSelected(QTableWidgetSelectionRange(row,0,row,0),True); table.setRangeSelected(QTableWidgetSelectionRange(row,change.column,row,change.column),True); table.scrollToItem(table.item(row,change.column))
        else: table.setRangeSelected(QTableWidgetSelectionRange(row,0,row,table.columnCount()-1),True)
        table.setFocus(); self.scroll_to(table,table.horizontalHeader().height()+table.rowViewportPosition(row),margin=160); self.flash(section)
    def start_trace(self,row,_column=None):
        if not self.controller.loaded: return
        state=self.controller.get_state(); entries=state.get('instruction_status',[])
        if not 0<=row<len(entries): return
        # Redraw the tables first so an earlier trace's painted cells are gone.
        self.trace_uid=entries[row]['id']; self.refresh(state)
        for section in self.highlight_trace(): self.flash(section)
    def clear_trace(self):
        self.trace_uid=None
        for t in self.findChildren(QTableWidget): t.clearSelection()
        self.refresh(self.controller.get_state())
    def trace_rows(self,change):
        # Rows of one trace item in its table (memory may cover several rows).
        if change.target!='memory': return [change.row]
        first=self.hardware_view.show_address(change.row); per_row=1 if self.hardware_view.memory_mode.currentText()==self.hardware_view.MODE_BYTE else 8
        last=(change.row+change.span-1-self.hardware_view.memory_start.value())//per_row
        return list(range(first,last+1))
    def highlight_trace(self):
        for t in self.findChildren(QTableWidget): t.clearSelection()
        touched=[]
        for change in self.current_changes:
            table=self.change_tables.get(change.target)
            if table is None: continue
            section=self.section_of(table)
            if section not in touched: touched.append(section)
            if change.row is None: continue
            for row in self.trace_rows(change):
                if not 0<=row<table.rowCount(): continue
                columns=[0,change.column] if change.column is not None and change.column<table.columnCount() else range(table.columnCount())
                for column in columns:
                    table.setRangeSelected(QTableWidgetSelectionRange(row,column,row,column),True)
                    # Paint the cell too, so the highlight shows even in tables without focus.
                    item=table.item(row,column)
                    if item is not None: item.setBackground(QColor('#1D4ED8')); item.setForeground(QColor('#FFFFFF'))
        return touched
    def show_trace(self,state,flash=False):
        uid=self.trace_uid; cycle=state.get('cycle',0)
        self.current_changes=trace_instruction(state,uid); self.changes_list.clear(); self.clear_trace_button.setVisible(True)
        self.changes_title.setText(f'Trace of I{uid} at cycle {cycle} ({len(self.current_changes)})')
        self.changes_hint.setText('Highlighted: everything it touches now. Click an item to jump.')
        if not self.current_changes:
            item=QListWidgetItem(f'I{uid} has not entered the machine yet at cycle {cycle}.'); item.setFlags(Qt.ItemFlag.NoItemFlags); self.changes_list.addItem(item)
            for t in self.findChildren(QTableWidget): t.clearSelection()
            return
        for i,change in enumerate(self.current_changes):
            item=QListWidgetItem(change.text); item.setData(Qt.ItemDataRole.UserRole,i); item.setToolTip(change.text); self.changes_list.addItem(item)
        touched=self.highlight_trace()
        if flash:
            for section in touched: self.flash(section)
    def update_changes(self,state,previous=None):
        self.clear_trace_button.setVisible(False); self.changes_hint.setText('Click an instruction (here or in its table) to trace everything it touches. Click any other change to jump to it.')
        self.current_changes=compute_changes(previous,state) if self.controller.loaded else []
        cycle=state.get('cycle',0); self.changes_list.clear()
        self.changes_title.setText(f'What changed in cycle {cycle} ({len(self.current_changes)})' if self.controller.loaded and cycle else 'What changed')
        if not self.controller.loaded: note='Load a program to see what changes each cycle.'
        elif cycle==0: note='Cycle 0: nothing has run yet. Press Next Cycle.'
        elif not self.current_changes: note='No visible changes this cycle (instructions are waiting or executing).'
        else: note=None
        if note:
            item=QListWidgetItem(note); item.setFlags(Qt.ItemFlag.NoItemFlags); self.changes_list.addItem(item); return
        for i,change in enumerate(self.current_changes):
            item=QListWidgetItem(change.text); item.setData(Qt.ItemDataRole.UserRole,i); item.setToolTip(change.text); self.changes_list.addItem(item)
    def update_nav(self,is_tomasulo):
        for i,(_,_,arch) in enumerate(self.nav_targets): self.nav_list.item(i).setHidden(arch=='pipeline' if is_tomasulo else arch=='tomasulo')
        self.fit_nav_list()
    def fit_nav_list(self,force=False):
        # The menu never grows past its items; the change list always keeps at least
        # 60% of the sidebar (the menu scrolls if it has less room).
        shown=sum(not self.nav_list.item(i).isHidden() for i in range(self.nav_list.count())); row=max(self.nav_list.sizeHintForRow(0),26) if self.nav_list.count() else 26
        self.nav_list.setMaximumHeight(shown*row+8)
        total=self.sidebar.height()
        # Re-split only when the menu changes or the window is resized, so a dragged split stays.
        if total>100 and (force or shown!=getattr(self,'nav_shown',None)):
            self.nav_shown=shown; menu=min(shown*row+8+30,int(total*0.4)); self.sidebar.setSizes([menu,total-menu])
    def toggle_sidebar(self):
        hidden=self.sidebar.isVisible(); self.sidebar.setVisible(not hidden)
        self.sidebar_button.setText('Show sidebar' if hidden else 'Hide sidebar')
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'sidebar'): QTimer.singleShot(0,lambda: self.fit_nav_list(force=True))
    def build_inputs(self,layout):
        g=QGroupBox('01 - Program Setup'); self.setup_group=g; form=QVBoxLayout(g); form.setSpacing(12)
        self.architecture_combo=QComboBox(); self.architecture_combo.addItems([Architecture.PIPELINE.value,Architecture.TOMASULO.value]); form.addWidget(QLabel('Architecture')); form.addWidget(self.architecture_combo)
        self.program_editor=QPlainTextEdit(); self.program_editor.setMinimumHeight(280); self.program_editor.setPlaceholderText('Enter assembly instructions...'); form.addWidget(QLabel('Assembly Instructions')); form.addWidget(self.program_editor)
        row=QHBoxLayout(); op=QPushButton('Open'); save=QPushButton('Save'); op.clicked.connect(self.open_program_file); save.clicked.connect(self.save_program_file); row.addWidget(op); row.addWidget(save); form.addLayout(row)
        self.register_editor=QPlainTextEdit(); self.register_editor.setFixedHeight(165); self.register_editor.setPlaceholderText('R1=100\nF2=5.0'); form.addWidget(QLabel('Initial Registers')); form.addWidget(self.register_editor)
        self.memory_editor=QPlainTextEdit(); self.memory_editor.setFixedHeight(120); self.memory_editor.setPlaceholderText('16=6.0\n80=1.5'); form.addWidget(QLabel('Initial Memory Overrides')); form.addWidget(self.memory_editor)
        note=QLabel('One assignment per line. Memory is byte-addressable: address=value stores the value as an 8-byte double (IEEE-754, big-endian) at that address. Bytes 0-79 start as 4, 2, 3, 6, 5, 10, 7, 8, 9, 9; the rest start at 0. Press Load Program to apply edits.'); note.setWordWrap(True); form.addWidget(note); layout.addWidget(g)
        self.architecture_combo.currentTextChanged.connect(self.change_architecture)
    def add_config_field(self,layout,key,label,default,minimum=1,maximum=1000):
        field=QSpinBox(); field.setRange(minimum,maximum); field.setValue(default); self.config_fields[key]=field; layout.addRow(label,field); return field
    def build_configuration(self,layout):
        specs=[('02 - Functional Unit Latencies',[('integer_latency','Integer (ADDI/SUBI/branch)',1,1,1000),('add_latency','ADD / SUB',4,1,1000),('multiply_latency','MUL',7,1,1000),('divide_latency','DIV',12,1,1000)]),('Cache Configuration',[('cache_size','Cache size (bytes)',128,1,65536),('block_size','Block size (bytes)',16,1,4096),('hit_latency','Hit latency',1,1,1000),('miss_penalty','Miss penalty',10,0,1000)]),('Tomasulo Configuration',[('integer_stations','Integer RS',3,1,32),('add_stations','Addition RS',3,1,32),('multiply_stations','Multiply RS',2,1,32),('divide_stations','Division RS',2,1,32),('load_buffers','Load buffers',3,1,32),('store_buffers','Store buffers',3,1,32),('address_latency','Address latency',1,1,32),('cdb_count','CDB count',1,1,32)]),('General Configuration',[('memory_size','Memory size (bytes)',1024,80,65536),('max_cycles','Cycle limit',10000,1,100000)])]
        for title,fields in specs:
            group=QGroupBox(title); form=QFormLayout(group); form.setSpacing(10)
            if not hasattr(self,'config_group'): self.config_group=group
            for args in fields: self.add_config_field(form,*args)
            if title=='Cache Configuration': self.cache_lines_label=QLabel('8 lines'); form.addRow('Lines',self.cache_lines_label); form.addRow('Mapping',QLabel('Fully associative (LRU)')); form.addRow('Write hit',QLabel('Write-through')); form.addRow('Write miss',QLabel('Write-allocate'))
            if title=='Tomasulo Configuration': self.tomasulo_group=group; form.addRow('Memory operations',QLabel('2 parallel')); group.hide()
            if title=='General Configuration': form.addRow('Initial predictor',QLabel('11 - Taken'))
            layout.addWidget(group)
        for key in ('cache_size','block_size'): self.config_fields[key].valueChanged.connect(self.update_cache_lines_label)
        self.update_cache_lines_label()
    def update_cache_lines_label(self,*_):
        try: self.cache_lines_label.setText(f"{self.cache_lines(self.config_value('cache_size'),self.config_value('block_size'))} lines")
        except ValueError as e: self.cache_lines_label.setText(str(e))
    def build_controls(self,layout):
        g=QGroupBox('Simulation Controls'); v=QVBoxLayout(g); row=QHBoxLayout(); row.setSpacing(10)
        for attr,text,action,shortcut in [('sidebar_button','Hide sidebar',self.toggle_sidebar,'Ctrl+B'),('load_button','Load Program',self.start_simulation,None),('previous_button','Previous',self.previous_cycle,'Ctrl+Left'),('next_button','Next Cycle',self.next_cycle,'Ctrl+Right'),('run_button','Run All',self.run_simulation,'Ctrl+Return'),('pause_button','Pause',self.pause_simulation,'Ctrl+P'),('reset_button','Reset',self.reset_simulation,'Ctrl+Shift+R')]:
            b=QPushButton(text); setattr(self,attr,b); b.clicked.connect(action); row.addWidget(b)
            if shortcut: b.setShortcut(shortcut)
        v.addLayout(row); nav=QHBoxLayout(); self.cycle_label=QLabel('Cycle: 0'); self.cycle_label.setStyleSheet('font-size:18px; font-weight:bold; color:#60A5FA;'); nav.addWidget(self.cycle_label)
        self.cycle_slider=QSlider(Qt.Orientation.Horizontal); self.cycle_slider.setRange(0,0); self.cycle_slider.valueChanged.connect(self.navigate_cycle); nav.addWidget(self.cycle_slider,1)
        nav.addWidget(QLabel('Delay (ms)')); self.speed=QSpinBox(); self.speed.setRange(20,2000); self.speed.setValue(150); self.speed.valueChanged.connect(self.change_speed); nav.addWidget(self.speed); v.addLayout(nav); layout.addWidget(g)
    def build_statistics(self,layout):
        g=QGroupBox('03 - Performance Statistics'); self.stats_group=g; grid=QGridLayout(g); grid.setSpacing(16)
        for i,(key,name) in enumerate([('cycles','Cycles'),('instructions','Completed'),('stalls','Stall cycles'),('flushes','Flushes'),('cpi','CPI'),('ipc','IPC'),('cache_hits','Cache Hits'),('cache_misses','Cache Misses'),('cache_hit_rate','Hit Rate'),('branch_accuracy','Branch Accuracy')]):
            w=QWidget(); v=QVBoxLayout(w); v.setContentsMargins(6,4,6,4); v.addWidget(QLabel(name)); value=QLabel('0'); value.setStyleSheet('font-size:21px; font-weight:bold; color:#60A5FA;'); v.addWidget(value); self.stat_labels[key]=value; grid.addWidget(w,i//5,i%5)
            if key=='stalls': w.setToolTip('Instruction-cycles spent stalled, summed over all instructions (structural, RAW, address-clash and CDB waits).')
        layout.addWidget(g)
    def build_views(self,layout):
        self.view_stack=ActiveStack(); self.view_stack.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.pipeline_view=PipelineView(); self.tomasulo_view=TomasuloView(); self.view_stack.addWidget(self.pipeline_view); self.view_stack.addWidget(self.tomasulo_view); layout.addWidget(self.view_stack)
        self.hardware_view=HardwareView(); layout.addWidget(self.hardware_view)
        g=QGroupBox('Simulation Event Log'); self.log_group=g; v=QVBoxLayout(g); self.event_log=QPlainTextEdit(); self.event_log.setReadOnly(True); self.event_log.setMinimumHeight(360); self.event_log.setMaximumBlockCount(10000); v.addWidget(self.event_log); layout.addWidget(g)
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
    @staticmethod
    def cache_lines(size,block):
        # Lines = total cache size / block size.
        if size<block: raise ValueError(f'Cache size ({size} B) must be at least one block ({block} B)')
        if size%block: raise ValueError(f'Cache size ({size} B) must be a multiple of the block size ({block} B)')
        return size//block
    def start_simulation(self):
        self.timer.stop()
        try:
            v=self.config_value; latencies={k:v(k) for k in ('integer_latency','add_latency','multiply_latency','divide_latency')}
            pipeline=PipelineConfig(**latencies,forwarding_enabled=True)
            tomasulo=TomasuloConfig(**latencies,**{k:v(k) for k in ('integer_stations','add_stations','multiply_stations','divide_stations','load_buffers','store_buffers','address_latency','cdb_count')},max_memory_operations=2)
            cache=CacheConfig(number_of_blocks=self.cache_lines(v('cache_size'),v('block_size')),block_size=v('block_size'),hit_latency=v('hit_latency'),miss_penalty=v('miss_penalty'))
            sim=SimulatorConfig(memory_size=v('memory_size'),initial_branch_prediction=3,max_cycles=v('max_cycles'))
            new=SimulationController(architecture=self.architecture_combo.currentText(),pipeline_config=pipeline,tomasulo_config=tomasulo,cache_config=cache,simulator_config=sim)
            state=new.load_program(self.program_editor.toPlainText(),initial_registers=self.parse_assignments(self.register_editor.toPlainText()),initial_memory=self.parse_assignments(self.memory_editor.toPlainText(),memory=True))
            self.controller=new; self.trace_uid=None; self.refresh(state); self.statusBar().showMessage('Program loaded successfully. Press Next Cycle or Run All.')
        except Exception as e: self.refresh(self.controller.get_state()); self.show_error(e)
    def change_architecture(self,architecture):
        self.timer.stop()
        self.trace_uid=None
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
        previous=self.controller.get_previous_state() if self.controller.loaded else None
        self.hardware_view.update_state(state,previous); self.update_statistics(state.get('statistics',{})); self.update_event_log()
        for t in self.findChildren(QTableWidget): t.clearSelection()
        self.update_nav(is_tomasulo)
        if self.trace_uid is not None and self.controller.loaded: self.show_trace(state)
        else: self.update_changes(state,previous)
        self.cycle_slider.blockSignals(True); self.cycle_slider.setRange(0,state.get('last_recorded_cycle',0)); self.cycle_slider.setValue(cycle); self.cycle_slider.blockSignals(False); self.update_buttons()
    def update_statistics(self,stats):
        for key,label in self.stat_labels.items():
            value=stats.get(key,0)
            if key=='branch_accuracy' and not stats.get('branch_predictions'): label.setText('N/A'); continue
            if key=='cache_hit_rate' and not (stats.get('cache_hits',0)+stats.get('cache_misses',0)): label.setText('N/A'); continue
            label.setText(f'{value:.2f}%' if key in ('cache_hit_rate','branch_accuracy') else f'{value:.3f}' if key in ('cpi','ipc') else str(value))
    def update_event_log(self):
        engine=self.controller.engine; events=engine.event_history[-500:] if engine else []
        self.event_log.setPlainText('\n'.join(f"Cycle {e['cycle']}: {e['message']}" for e in events)); bar=self.event_log.verticalScrollBar(); bar.setValue(bar.maximum())
    def update_buttons(self):
        loaded=self.controller.loaded; running=self.timer.isActive(); next_ok=loaded and not running and self.controller.can_go_next
        self.previous_button.setEnabled(loaded and not running and self.controller.can_go_previous); self.next_button.setEnabled(next_ok); self.run_button.setEnabled(next_ok); self.pause_button.setEnabled(running); self.reset_button.setEnabled(loaded); self.load_button.setEnabled(not running); self.cycle_slider.setEnabled(loaded and not running); self.architecture_combo.setEnabled(not running)
    def show_error(self,error): QMessageBox.critical(self,'Simulation Error',str(error))
