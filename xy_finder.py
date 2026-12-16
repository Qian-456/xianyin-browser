"""Local command finder. No execution or model calls."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication,QDialog,QLabel,QLineEdit,QListWidget,
                               QPushButton,QVBoxLayout,QHBoxLayout,QPlainTextEdit)
from xy_search import search
from xy_catalog import describe


class Finder(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle('弦音 · 查找操作')
        self.resize(680,540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20,20,20,20)
        layout.addWidget(QLabel('查找操作    /    仅查询本地命令，不会执行'))
        self.query = QLineEdit()
        self.query.setPlaceholderText('输入操作或路径，例如 冻结首行、批量改名、圈出按钮')
        self.query.setClearButtonEnabled(True)
        self.query.setMaxLength(100)
        layout.addWidget(self.query)
        self.results = QListWidget()
        self.results.setStyleSheet('QListWidget::item{padding:7px} QListWidget::item:selected{background:#564598;color:white}')
        layout.addWidget(self.results,3)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        layout.addWidget(self.details,2)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.count = QLabel()
        bar.addWidget(self.count,1)
        self.copy = QPushButton('复制帮助命令')
        self.copy.setObjectName('go')
        self.copy.setAutoDefault(False)
        self.copy.clicked.connect(self.copy_help)
        bar.addWidget(self.copy)
        self.results.currentRowChanged.connect(self.select)
        self.query.textChanged.connect(self.update_results)
        self.query.returnPressed.connect(self.results.setFocus)
        self.update_results('')

    def update_results(self,text):
        self.results.clear()
        try:
            if text.strip():
                data = search([text,'--limit','20'])
                self.rows = data['items']
                self.count.setText(f"显示 {len(self.rows)} / {data['total']} 项")
            else:
                self.rows = [search([q,'--limit','1'])['items'][0] for q in
                             ('网页搜索结果','冻结首行','按大小找文件','圈出按钮')]
                self.count.setText('常用操作')
        except ValueError:
            self.rows = []
        for row in self.rows:
            self.results.addItem(row['title']+'    ·    '+row['path'])
        if not self.rows:
            self.count.setText('无匹配')
            self.details.setPlainText('试试更短的关键词，例如「文件」「Excel」「网页」。')
            self.copy.setEnabled(False)
        else:
            self.results.setCurrentRow(0)

    def select(self,i):
        if i < 0:
            return
        item = self.rows[i]
        info = describe(item['path'],False)
        state = {'session_required':'需要 xy session 窗口','ready':'本地命令',
                 'missing_dependency':'缺少 '+info['requires'],'check_installation':'需检查安装'}
        lines = [state[item['status']]+'    ·    '+info['check'],'.\\xy.cmd '+item['help'][3:]]
        for flag,opt in info['options'].items():
            lines.append(flag+'   '+('必填' if opt['required'] else '可选')+'   '+opt['hint'])
        self.details.setPlainText('\n'.join(lines))
        self.copy.setEnabled(True)
        self.copy.setText('复制帮助命令')

    def copy_help(self):
        QApplication.clipboard().setText('.\\xy.cmd '+self.rows[self.results.currentRow()]['help'][3:])
        self.copy.setText('已复制')


def open_finder(w):
    if not hasattr(w,'xy_finder'):
        w.xy_finder = Finder(w)
    dialog = w.xy_finder
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    dialog.query.setFocus()
    dialog.query.selectAll()
