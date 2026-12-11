from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QGroupBox, QVBoxLayout, QSizePolicy
from PySide6.QtGui import QColor
from PySide6.QtCore import Qt

COLORS = {'fetch':'#334155','decode':'#6D28D9','execute':'#1D4ED8','memory':'#0F766E','write':'#15803D','stall':'#991B1B','wait':'#92400E','address':'#7C3AED','inactive':'#94A3B8'}
STYLE_SHEET = '''
QWidget { background:#0F172A; color:#E2E8F0; font-family:Segoe UI; font-size:13px; }
QGroupBox { border:1px solid #334155; border-radius:10px; margin-top:20px; padding:14px; font-weight:bold; }
QGroupBox::title { subcontrol-origin:margin; left:14px; padding:0 8px; color:#93C5FD; font-size:15px; }
QPushButton { background:#1D4ED8; color:white; border:none; border-radius:6px; padding:10px 16px; font-weight:600; }
QPushButton:hover { background:#2563EB; } QPushButton:disabled { background:#334155; color:#94A3B8; }
QLineEdit,QPlainTextEdit,QComboBox,QSpinBox { background:#111827; border:1px solid #334155; border-radius:5px; padding:7px; }
QPlainTextEdit { font-family:Consolas; }
QTableWidget { background:#111827; alternate-background-color:#1E293B; gridline-color:#334155; border:1px solid #334155; selection-background-color:#1D4ED8; selection-color:#FFFFFF; }
QSplitter::handle:vertical { background:#334155; margin:3px 40px; border-radius:2px; } QSplitter::handle:vertical:hover { background:#60A5FA; }
QTableWidget::item:selected, QTableWidget::item:selected:!active { background:#1D4ED8; color:#FFFFFF; }
QListWidget { background:#111827; border:1px solid #334155; border-radius:6px; padding:2px; }
QListWidget::item { padding:4px 6px; border-bottom:1px solid #1E293B; } QListWidget::item:hover { background:#1E293B; } QListWidget::item:selected { background:#1D4ED8; color:#FFFFFF; }
QHeaderView::section { background:#1E293B; color:#93C5FD; border:none; padding:8px; font-weight:bold; }
QScrollArea { border:none; } QScrollBar:vertical { background:#1E293B; width:14px; } QScrollBar:horizontal { background:#1E293B; height:14px; }
QScrollBar::handle { background:#64748B; border-radius:6px; min-height:35px; min-width:35px; }
QScrollBar::add-line,QScrollBar::sub-line { width:0; height:0; }
QSlider::groove:horizontal { background:#334155; height:6px; } QSlider::handle:horizontal { background:#60A5FA; width:15px; margin:-5px 0; border-radius:7px; }
'''

def create_table(headers=None):
    t=QTableWidget(); t.setAlternatingRowColors(True)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.verticalHeader().hide(); t.verticalHeader().setDefaultSectionSize(34)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    t.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    t.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    if headers:
        t.setColumnCount(len(headers)); t.setHorizontalHeaderLabels(headers)
    expand_table(t); return t

def expand_table(table, minimum_rows=2, maximum_rows=40):
    rows=min(table.rowCount(),maximum_rows)
    height=max(42,table.horizontalHeader().sizeHint().height())+max(minimum_rows,rows)*34+22
    table.setFixedHeight(height)
    table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if table.rowCount()>maximum_rows else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

def display_value(v):
    return '-' if v is None else ('Yes' if v else 'No') if isinstance(v,bool) else str(v)

def set_cell(table,row,column,value,background=None,foreground=None,tooltip=None):
    item=QTableWidgetItem(display_value(value)); item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    if background: item.setBackground(QColor(background))
    if foreground: item.setForeground(QColor(foreground))
    if tooltip: item.setToolTip(tooltip)
    table.setItem(row,column,item); return item

def populate_table(table,headers,rows):
    table.setUpdatesEnabled(False)
    try:
        table.clearContents(); table.setColumnCount(len(headers)); table.setHorizontalHeaderLabels(headers); table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,v in enumerate(row): set_cell(table,i,j,v)
        expand_table(table)
    finally: table.setUpdatesEnabled(True)

def make_section(title,widget):
    group=QGroupBox(title); layout=QVBoxLayout(group); layout.setContentsMargins(16,22,16,16); layout.setSpacing(14); layout.addWidget(widget); return group

def stage_color(s):
    return COLORS['fetch'] if s in ('F','IF','ISSUE') else COLORS['decode'] if s in ('D','ID') else COLORS['write'] if s in ('WB','W') else COLORS['memory'] if s=='MEM' else COLORS['stall'] if s in ('s','FL') else COLORS['wait'] if s=='WAIT' else COLORS['address'] if s in ('ADDR','BUFFER') else COLORS['execute'] if s else None

def update_timeline(table,state,width=60):
    cycle=state.get('cycle',0); entries=state.get('instruction_status',[])
    # Keep full timeline available with horizontal scrolling.
    table.setUpdatesEnabled(False)
    try:
        table.clearContents(); table.setColumnCount(cycle+1); table.setHorizontalHeaderLabels(['Instruction']+[str(c) for c in range(1,cycle+1)]); table.setRowCount(len(entries))
        h=table.horizontalHeader(); h.setStretchLastSection(False); h.setSectionResizeMode(QHeaderView.ResizeMode.Fixed); h.setDefaultSectionSize(width); h.setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents)
        for i,e in enumerate(entries):
            set_cell(table,i,0,f"I{e['id']}: {e['instruction']}"+(' [FLUSHED]' if e.get('status')=='FLUSHED' else ''))
            for c,s in e.get('timing',{}).items():
                if 1<=c<=cycle: set_cell(table,i,c,s,background=stage_color(s),tooltip=e.get('stall_reasons',{}).get(c))
        expand_table(table)
    finally: table.setUpdatesEnabled(True)
