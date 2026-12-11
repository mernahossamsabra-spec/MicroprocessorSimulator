from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel
from gui.styles import create_table,make_section,populate_table,set_cell,update_timeline,COLORS

class TomasuloView(QWidget):
    def __init__(self):
        super().__init__(); layout=QVBoxLayout(self); layout.setSpacing(24); layout.setContentsMargins(0,0,0,0)
        # Label and table sit directly in the section so the section grows with the table.
        self.queue_status=QLabel('PC: 0'); self.queue_table=create_table(); queue_section=make_section('Instruction Queue (not yet issued)',self.queue_table); queue_section.layout().insertWidget(0,self.queue_status); layout.addWidget(queue_section)
        self.sections=[('Instruction Queue',queue_section)]; names={'instruction_table':'Instruction Status','reservation_table':'Reservation Stations','load_table':'Load Buffers','store_table':'Store Buffers','address_table':'Address Calculation','cdb_table':'Common Data Bus','timeline':'Timeline'}
        for attr,title in [('instruction_table','Tomasulo - Instruction Status'),('reservation_table','Reservation Stations'),('load_table','Load Buffers'),('store_table','Store Buffers'),('address_table','Effective Address Calculation'),('cdb_table','Common Data Bus'),('timeline','Cycle-by-Cycle Timeline')]:
            table=create_table(); setattr(self,attr,table); section=make_section(title,table); layout.addWidget(section); self.sections.append((names[attr],section))
            if attr=='reservation_table':
                self.note=QLabel('Busy = 0: fields are inactive. A non-empty Q field invalidates the corresponding V field.'); self.note.setWordWrap(True); layout.addWidget(self.note)
            if attr=='address_table':
                self.address_status=QLabel('Address unit: Idle'); self.address_status.setWordWrap(True); layout.addWidget(self.address_status)
    def update_state(self,state):
        queue=state.get('instruction_queue',[]); pending=state.get('pending_branch')
        populate_table(self.queue_table,['PC','Label','Instruction','Note'],[[e.get('pc'),e.get('label') or '',e.get('instruction'),'Next to issue' if e.get('next') else ''] for e in queue])
        for i,e in enumerate(queue):
            if e.get('next'): set_cell(self.queue_table,i,3,'Next to issue',background=COLORS['fetch'])
        self.queue_status.setText(f"PC: {state.get('pc',0)}"+(f" | Issuing on the predicted path of I{pending} (held until it resolves)" if pending else '')+(' | Queue empty: every instruction has issued' if state.get('loaded') and not queue else ''))
        specs=[(self.instruction_table,'instruction_status',['ID','Instruction','RS / Buffer','Issue','Addr Start','Addr End','EX Start','EX End','Write','Status'],['id','instruction','station','issue','address_start','address_end','execution_start','execution_end','write_result','status']),
        (self.reservation_table,'reservation_stations',['Name','Busy','Op','Vj','Vk','Qj','Qk','A','Remaining'],['name','busy','op','Vj','Vk','Qj','Qk','A','remaining_cycles']),
        (self.load_table,'load_buffers',['Name','Busy','A','Destination','Result','Request ID','Latency','Hit','Completed'],['name','busy','A','destination','result','memory_request_id','memory_latency','cache_hit','completed']),
        (self.store_table,'store_buffers',['Name','Busy','A','V','Q','Request ID','Latency','Hit','Completed'],['name','busy','A','V','Q','memory_request_id','memory_latency','cache_hit','completed'])]
        for table,key,headers,fields in specs:
            rows=[[e.get(k) for k in fields] for e in state.get(key,[])]; populate_table(table,headers,rows)
            if key=='instruction_status': continue
            for i,row in enumerate(rows):
                if not row[1]:
                    for j in range(2,len(row)): set_cell(table,i,j,row[j],foreground=COLORS['inactive'],tooltip='Inactive / dirty field')
                else:
                    set_cell(table,i,1,1,background=COLORS['write'])
                    pairs=[(3,5),(4,6)] if key=='reservation_stations' else [(3,4)] if key=='store_buffers' else []
                    for v,q in pairs:
                        if row[q] is not None: set_cell(table,i,v,row[v],foreground='#FBBF24',tooltip='Dirty operand: waiting for producer')
        unit=state.get('address_unit',{}); fields=['instruction_id','instruction','base_value','base_tag','store_value','store_tag','address','remaining_cycles','calculated']
        populate_table(self.address_table,['ID','Instruction','Base Value','Base Tag','Store Value','Store Tag','Address','Remaining','Calculated'],[[e.get(k) for k in fields] for e in unit.get('queue',[])])
        self.address_status.setText('Address unit: '+(unit.get('stall_reason') or ('Processing' if unit.get('queue') else 'Idle')))
        bus=state.get('common_data_bus',{}); rows=[]
        for key,label,cycle_key in [('broadcasts','Broadcast','cycle'),('pending','Pending','ready_cycle')]:
            for e in bus.get(key,[]): rows.append([e.get('tag'),e.get('value'),e.get('instruction_id'),e.get(cycle_key),label])
        populate_table(self.cdb_table,['Tag','Value','Instruction ID','Cycle','Status'],rows)
        for i,row in enumerate(rows): set_cell(self.cdb_table,i,4,row[4],background=COLORS['write'] if row[4]=='Broadcast' else COLORS['wait'])
        update_timeline(self.timeline,state,70)
