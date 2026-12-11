import struct
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QSpinBox,QComboBox
from gui.styles import create_table,make_section,populate_table,set_cell

class HardwareView(QWidget):
    def __init__(self):
        super().__init__(); layout=QVBoxLayout(self); layout.setSpacing(24); layout.setContentsMargins(0,0,0,0)
        row=QHBoxLayout(); row.setSpacing(24)
        self.integer_table=create_table(); self.floating_table=create_table()
        integer=make_section('Integer Registers',self.integer_table); floating=make_section('Floating-point Registers',self.floating_table); row.addWidget(integer,1); row.addWidget(floating,1); layout.addLayout(row)
        self.cache_statistics=QLabel(); layout.addWidget(self.cache_statistics)
        self.cache_table=create_table(); cache=make_section('Cache Lines',self.cache_table); layout.addWidget(cache)
        self.request_table=create_table(); requests=make_section('Pending Memory Requests',self.request_table); layout.addWidget(requests)
        memory=QWidget(); ml=QVBoxLayout(memory); controls=QHBoxLayout()
        self.memory_start=QSpinBox(); self.memory_start.setRange(0,1000000); self.memory_start.setSingleStep(8)
        self.memory_count=QSpinBox(); self.memory_count.setRange(1,1024); self.memory_count.setValue(16)
        self.memory_mode=QComboBox(); self.memory_mode.addItems([self.MODE_DOUBLE,self.MODE_BYTE])
        controls.addWidget(QLabel('Starting address:')); controls.addWidget(self.memory_start); controls.addWidget(QLabel('Rows:')); controls.addWidget(self.memory_count); controls.addWidget(QLabel('View:')); controls.addWidget(self.memory_mode); controls.addStretch(); ml.addLayout(controls)
        note=QLabel('Byte-addressable memory. Each double occupies 8 consecutive bytes in IEEE-754 format, most significant byte at the lowest address (big-endian). Bytes changed in the last cycle are highlighted.'); note.setWordWrap(True); ml.addWidget(note)
        self.memory_table=create_table(); ml.addWidget(self.memory_table); memory_section=make_section('Main Memory',memory); layout.addWidget(memory_section)
        predictor=QWidget(); pl=QVBoxLayout(predictor); self.predictor_bits=QLabel('11'); self.predictor_bits.setStyleSheet('font-size:36px; color:#60A5FA; font-weight:bold;'); pl.addWidget(self.predictor_bits)
        self.predictor_name=QLabel('Strongly Taken'); pl.addWidget(self.predictor_name)
        row=QHBoxLayout(); self.state_labels=[]
        for bits,name in [('00','Strong NT'),('01','Weak NT'),('10','Weak T'),('11','Strong T')]:
            label=QLabel(bits+' - '+name); row.addWidget(label,1); self.state_labels.append(label)
        pl.addLayout(row); pl.addWidget(QLabel('Taken: increment | Not taken: decrement'))
        self.predictor_table=create_table(); pl.addWidget(self.predictor_table); predictor_section=make_section('Branch Predictor',predictor); layout.addWidget(predictor_section)
        self.sections=[('Registers',integer),('Cache Lines',cache),('Memory Requests',requests),('Main Memory',memory_section),('Branch Predictor',predictor_section)]
        self.current_memory={}; self.previous_memory={}; self.memory_cycle=None; self.memory_start.valueChanged.connect(self.refresh_memory); self.memory_count.valueChanged.connect(self.refresh_memory); self.memory_mode.currentTextChanged.connect(self.refresh_memory)
    def update_state(self,state,previous=None):
        registers=state.get('registers',{}); tags=registers.get('tags',{})
        for key,table in [('integer',self.integer_table),('floating',self.floating_table)]:
            rows=[[r,self.register_text(v) if key=='floating' else v,tags.get(r),'Waiting' if tags.get(r) else 'Ready'] for r,v in registers.get(key,{}).items()]; populate_table(table,['Register','Value','Qi','Status'],rows)
            for i,row in enumerate(rows):
                if row[2] is not None: set_cell(table,i,2,row[2],background='#92400E'); set_cell(table,i,1,row[1],foreground='#94A3B8',tooltip='Previous value; result pending')
        cache=state.get('cache',{}); self.cache_statistics.setText(f"Cache hits: {cache.get('hits',0)} | Misses: {cache.get('misses',0)} | Hit rate: {cache.get('hit_rate',0):.2f}%")
        rows=[[e.get('index'),int(e.get('valid',False)),e.get('tag'),self.block_range(e),e.get('last_used') if e.get('valid') else None,' '.join(f'{b:02X}' for b in e.get('data',[]))] for e in cache.get('lines',[])]; populate_table(self.cache_table,['Line','Valid','Tag (block #)','Addresses','Last used (LRU)','Data (hex bytes)'],rows)
        for i,row in enumerate(rows):
            if row[1]: set_cell(self.cache_table,i,1,1,background='#15803D')
        keys=['request_id','operation','address','block_number','remaining_cycles','hit']; populate_table(self.request_table,['ID','Operation','Address','Block','Remaining Cycles','Hit'],[[e.get(k) for k in keys] for e in cache.get('pending_requests',[])])
        self.track_memory(state,previous); self.refresh_memory()
        p=state.get('branch_predictor',{}); bits=p.get('bits','11'); self.predictor_bits.setText(bits); self.predictor_name.setText(str(p.get('state','Strongly Taken')))
        populate_table(self.predictor_table,['Metric','Value'],[['Next prediction',p.get('prediction','-')],['Total predictions',p.get('total_predictions',0)],['Correct predictions',p.get('correct_predictions',0)],['Incorrect predictions',p.get('incorrect_predictions',0)],['Accuracy',f"{p.get('accuracy',0):.2f}%"]])
        for i,label in enumerate(self.state_labels): label.setStyleSheet('padding:12px; border-radius:6px; background:'+('#1D4ED8' if i==int(bits,2) else '#1E293B'))
    @staticmethod
    def register_text(value):
        # FP registers show decimal values: 4.00, 2.50, 0.125 (two decimals unless more are needed).
        if not isinstance(value,float) or value!=value or value in (float('inf'),float('-inf')): return value
        text=f'{value:.2f}'
        return text if abs(float(text)-value)<1e-12 else f'{value:.10g}'
    MODE_DOUBLE='8 bytes per row (double)'
    MODE_BYTE='1 byte per row'
    @staticmethod
    def block_range(line):
        data=line.get('data',[]); block=line.get('block_number')
        if not line.get('valid') or block is None or not data: return '-'
        start=block*len(data); return f'{start}-{start+len(data)-1}'
    def track_memory(self,state,previous=None):
        # Keep the previous cycle's bytes so changed bytes can be highlighted (also when stepping back).
        memory=state.get('memory',{}); cycle=state.get('cycle',0)
        if previous is not None: self.previous_memory=previous.get('memory',{})
        elif self.memory_cycle is not None and cycle==self.memory_cycle+1: self.previous_memory=self.current_memory
        else: self.previous_memory=memory
        self.current_memory=memory; self.memory_cycle=cycle
    def show_address(self,address):
        # Make sure the address is on screen and return its row in the memory table.
        start=self.memory_start.value(); count=self.memory_count.value(); per_row=1 if self.memory_mode.currentText()==self.MODE_BYTE else 8
        if not start<=address<start+count*per_row: self.memory_start.setValue(address-address%8)
        return (address-self.memory_start.value())//per_row
    def changed(self,address):
        return address in self.previous_memory and self.previous_memory[address]!=self.current_memory.get(address)
    def refresh_memory(self,*_):
        mem=self.current_memory; start=self.memory_start.value(); count=self.memory_count.value(); highlight='#B45309'
        if self.memory_mode.currentText()==self.MODE_BYTE:
            addresses=[a for a in range(start,start+count) if a in mem]
            populate_table(self.memory_table,['Address','Address (Hex)','Byte (Hex)','Byte (Binary)','Part of double at'],[[a,f'0x{a:04X}',f'{mem[a]:02X}',f'{mem[a]:08b}',a-a%8] for a in addresses])
            for i,a in enumerate(addresses):
                if self.changed(a):
                    for j in range(5): set_cell(self.memory_table,i,j,self.memory_table.item(i,j).text(),background=highlight,tooltip='Changed in the last cycle')
            return
        rows=[]; changed_rows=[]
        for r in range(count):
            a=start+8*r
            if a+8>len(mem) or a+7 not in mem: break
            raw=bytes(mem[a+k] for k in range(8)); value=struct.unpack('>d',raw)[0]
            rows.append([f'{a}-{a+7}',f'0x{a:04X}',' '.join(f'{b:02X}' for b in raw),' '.join(f'{b:08b}' for b in raw),f'{value:.2f}' if abs(value)<1e15 and value==value else repr(value)])
            if any(self.changed(a+k) for k in range(8)): changed_rows.append(len(rows)-1)
        populate_table(self.memory_table,['Addresses','Start (Hex)','Bytes (Hex)','Bytes (Binary)','Double value'],rows)
        for i in changed_rows:
            for j in range(5): set_cell(self.memory_table,i,j,self.memory_table.item(i,j).text(),background=highlight,tooltip='Changed in the last cycle')
