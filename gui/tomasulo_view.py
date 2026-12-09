from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel
from gui.styles import create_table,make_section,populate_table,set_cell,update_timeline,COLORS

class TomasuloView(QWidget):
    def __init__(self):
        super().__init__(); layout=QVBoxLayout(self); layout.setSpacing(24); layout.setContentsMargins(0,0,0,0)
        for attr,title in [('instruction_table','Tomasulo - Instruction Status'),('reservation_table','Reservation Stations'),('load_table','Load Buffers'),('store_table','Store Buffers'),('address_table','Effective Address Calculation'),('cdb_table','Common Data Bus'),('timeline','Cycle-by-Cycle Timeline')]:
            table=create_table(); setattr(self,attr,table); layout.addWidget(make_section(title,table))
            if attr=='reservation_table':
                self.note=QLabel('Busy = 0: fields are inactive. A non-empty Q field invalidates the corresponding V field.'); self.note.setWordWrap(True); layout.addWidget(self.note)
            if attr=='address_table':
                self.address_status=QLabel('Address unit: Idle'); self.address_status.setWordWrap(True); layout.addWidget(self.address_status)
    def update_state(self,state):
        specs=[(self.instruction_table,'instruction_status',['ID','Instruction','RS','Issue','Addr Start','Addr End','Buffer','EX Start','EX End','Write','Status'],['id','instruction','station','issue','address_start','address_end','buffer_cycle','execution_start','execution_end','write_result','status']),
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
