from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QSpinBox
from gui.styles import create_table,make_section,populate_table,set_cell

class HardwareView(QWidget):
    def __init__(self):
        super().__init__(); layout=QVBoxLayout(self); layout.setSpacing(24); layout.setContentsMargins(0,0,0,0)
        row=QHBoxLayout(); row.setSpacing(24)
        self.integer_table=create_table(); self.floating_table=create_table()
        row.addWidget(make_section('Integer Registers',self.integer_table),1); row.addWidget(make_section('Floating-point Registers',self.floating_table),1); layout.addLayout(row)
        self.cache_statistics=QLabel(); layout.addWidget(self.cache_statistics)
        self.cache_table=create_table(); layout.addWidget(make_section('Cache Lines',self.cache_table))
        self.request_table=create_table(); layout.addWidget(make_section('Pending Memory Requests',self.request_table))
        memory=QWidget(); ml=QVBoxLayout(memory); controls=QHBoxLayout()
        self.memory_start=QSpinBox(); self.memory_start.setRange(0,1000000)
        self.memory_count=QSpinBox(); self.memory_count.setRange(8,1024); self.memory_count.setValue(32)
        controls.addWidget(QLabel('Starting address:')); controls.addWidget(self.memory_start); controls.addWidget(QLabel('Rows:')); controls.addWidget(self.memory_count); controls.addStretch(); ml.addLayout(controls)
        self.memory_table=create_table(); ml.addWidget(self.memory_table); layout.addWidget(make_section('Main Memory',memory))
        predictor=QWidget(); pl=QVBoxLayout(predictor); self.predictor_bits=QLabel('11'); self.predictor_bits.setStyleSheet('font-size:36px; color:#60A5FA; font-weight:bold;'); pl.addWidget(self.predictor_bits)
        self.predictor_name=QLabel('Strongly Taken'); pl.addWidget(self.predictor_name)
        row=QHBoxLayout(); self.state_labels=[]
        for bits,name in [('00','Strong NT'),('01','Weak NT'),('10','Weak T'),('11','Strong T')]:
            label=QLabel(bits+' - '+name); row.addWidget(label,1); self.state_labels.append(label)
        pl.addLayout(row); pl.addWidget(QLabel('Taken: increment | Not taken: decrement'))
        self.predictor_table=create_table(); pl.addWidget(self.predictor_table); layout.addWidget(make_section('Branch Predictor',predictor))
        self.current_memory={}; self.memory_start.valueChanged.connect(self.refresh_memory); self.memory_count.valueChanged.connect(self.refresh_memory)
    def update_state(self,state):
        registers=state.get('registers',{}); tags=registers.get('tags',{})
        for key,table in [('integer',self.integer_table),('floating',self.floating_table)]:
            rows=[[r,v,tags.get(r),'Waiting' if tags.get(r) else 'Ready'] for r,v in registers.get(key,{}).items()]; populate_table(table,['Register','Value','Qi','Status'],rows)
            for i,row in enumerate(rows):
                if row[2] is not None: set_cell(table,i,2,row[2],background='#92400E'); set_cell(table,i,1,row[1],foreground='#94A3B8',tooltip='Previous value; result pending')
        cache=state.get('cache',{}); self.cache_statistics.setText(f"Cache hits: {cache.get('hits',0)} | Misses: {cache.get('misses',0)} | Hit rate: {cache.get('hit_rate',0):.2f}%")
        rows=[[e.get('index'),int(e.get('valid',False)),e.get('tag'),e.get('block_number'),', '.join(map(str,e.get('data',[])))] for e in cache.get('lines',[])]; populate_table(self.cache_table,['Index','Valid','Tag','Block','Data'],rows)
        for i,row in enumerate(rows):
            if row[1]: set_cell(self.cache_table,i,1,1,background='#15803D')
        keys=['request_id','operation','address','block_number','remaining_cycles','hit']; populate_table(self.request_table,['ID','Operation','Address','Block','Remaining Cycles','Hit'],[[e.get(k) for k in keys] for e in cache.get('pending_requests',[])])
        self.current_memory=state.get('memory',{}); self.refresh_memory()
        p=state.get('branch_predictor',{}); bits=p.get('bits','11'); self.predictor_bits.setText(bits); self.predictor_name.setText(str(p.get('state','Strongly Taken')))
        populate_table(self.predictor_table,['Metric','Value'],[['Next prediction',p.get('prediction','-')],['Total predictions',p.get('total_predictions',0)],['Correct predictions',p.get('correct_predictions',0)],['Incorrect predictions',p.get('incorrect_predictions',0)],['Accuracy',f"{p.get('accuracy',0):.2f}%"]])
        for i,label in enumerate(self.state_labels): label.setStyleSheet('padding:12px; border-radius:6px; background:'+('#1D4ED8' if i==int(bits,2) else '#1E293B'))
    def refresh_memory(self,*_):
        start=self.memory_start.value(); count=self.memory_count.value(); populate_table(self.memory_table,['Address (Decimal)','Address (Hex)','Value'],[[a,hex(a),self.current_memory[a]] for a in range(start,start+count) if a in self.current_memory])
