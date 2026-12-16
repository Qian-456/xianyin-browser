"""Local command finder with explicit preview and confirmation."""
from pathlib import Path
import json
from PySide6.QtCore import Qt,QSettings
from PySide6.QtNetwork import QNetworkAccessManager
from PySide6.QtWidgets import QFileDialog,QMessageBox
from PySide6.QtWidgets import (QApplication,QDialog,QLabel,QLineEdit,QListWidget,
                               QPushButton,QVBoxLayout,QHBoxLayout,QPlainTextEdit)
from xy_search import search
from xy_catalog import describe, COMMANDS
from xy_picker import Runner


class Finder(Runner):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle('弦音 · 查找操作')
        self.resize(680,540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20,20,20,20)
        layout.addWidget(QLabel('查找操作    /    输入只检索，选择后核对参数再执行'))
        self.query = QLineEdit()
        self.query.setPlaceholderText('输入操作或路径，例如 冻结首行、批量改名、圈出按钮')
        self.query.setClearButtonEnabled(True)
        self.query.setMaxLength(512)
        self.net = QNetworkAccessManager(self)
        self.plan_id = 0
        self.document = None
        self.file_button = QPushButton('选择文档')
        self.plan_button = QPushButton()
        controls = QHBoxLayout()
        layout.addLayout(controls)
        for button,slot in [(self.file_button,self.choose_file),(self.plan_button,self.plan_command)]:
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            controls.addWidget(button)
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
        self.go = QPushButton('填写参数')
        self.go.setAutoDefault(False)
        self.go.clicked.connect(self.execute_selected)
        bar.addWidget(self.go)
        self.results.currentRowChanged.connect(self.select)
        self.query.textChanged.connect(self.update_results)
        self.query.returnPressed.connect(self.results.setFocus)
        self.update_results('')

    def choose_file(self):
        name,_ = QFileDialog.getOpenFileName(self,'选择可信文档，取消清除选择','',
                                             '文档 (*.xlsx *.docx *.pptx *.ods *.odt)')
        self.document = Path(name) if name else None
        self.file_button.setText(self.document.name[:28] if name else '选择文档')
        self.update_results(self.query.text())

    def plan_command(self):
        if self.running or not self.query.text().strip():
            return
        import planning_model
        from xy_planner import Plan, PROMPT
        key = planning_model.api_key('',QSettings('BrowserAssistantDemo','Voice').value('dashscopeConfig',''))
        if not key:
            self.details.setPlainText('请先配置百炼密钥。')
            return
        goal = self.query.text()
        plan = self.repair
        if not plan:
            self.update_results(goal)
            try:
                plan = Plan(goal,self.document)
            except Exception:
                self.details.setPlainText('无法安全读取文档，请检查文件。')
                return
        self.plan_id += 1
        ticket = self.plan_id
        def current():
            return self.isVisible() and ticket==self.plan_id and not self.running
        def ask():
            context = plan.context()
            planning_model.decide(self.net,key,goal,[],context,receive,instructions=PROMPT)
            self.count.setText('规划中…')
        def receive(obj):
            if not current():
                return
            self.count.setText('规划结束')
            if obj.get('stop') or obj.get('action')=='stop':
                self.details.setPlainText(str(obj.get('reason') or '未找到合适操作。'))
                return
            try:
                choice = plan.accept(obj)
                if not choice:
                    ask()
                    return
            except (ValueError,OSError) as exc:
                self.details.setPlainText(str(exc))
                return
            path,params = choice
            self.rows = [dict(path=path,title=COMMANDS[path].title,help='xy '+path.replace('.',' ')+' --help')]
            self.results.clear()
            self.results.addItem(COMMANDS[path].title+'    ·    '+path)
            self.results.setCurrentRow(0)
            self.prefill = (plan,path,params)
            self.details.appendPlainText('建议参数（请核对）\n'+json.dumps(params,ensure_ascii=False,indent=2))
        warning = QMessageBox(self)
        warning.setWindowTitle('千问规划')
        warning.setTextFormat(Qt.PlainText)
        warning.setText('发送以下指令、结构和错误分类到百炼？可能补查一次接口。执行前仍需确认。\n'
                        +goal+'\n'+json.dumps(plan.feedback,ensure_ascii=False))
        warning.setDetailedText(json.dumps(plan.structure,ensure_ascii=False,indent=2))
        warning.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
        warning.setDefaultButton(QMessageBox.No)
        if warning.exec()==QMessageBox.Yes and current():
            self.update_results(goal)
            ticket = self.plan_id
            try:
                ask()
            except (OSError,ValueError):
                self.details.setPlainText('文件已变化，请重新规划。')

    def hideEvent(self,event):
        self.update_results(self.query.text())
        self.document = None
        self.file_button.setText('选择文档')
        super().hideEvent(event)

    def update_results(self,text):
        self.plan_id += 1
        self.prefill = self.repair = None
        self.plan_button.setText('千问规划')
        self.selected_token = None
        self.go.setEnabled(False)
        self.results.clear()
        try:
            if text.strip():
                data = search([text[:120],'--limit','20'])
                self.rows = data['items']
                self.count.setText(f"显示 {len(self.rows)} / {data['total']} 项")
            else:
                self.rows = [dict(title=spec.title,path=key,help='xy '+key.replace('.',' ')+' --help')
                             for key,spec in sorted(COMMANDS.items())]
                self.count.setText(f'全部 {len(self.rows)} 项')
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
        self.selected_token = None
        self.refresh_button()
        info = describe(item['path'],True)
        state = {'session_required':'需要 xy session 窗口','ready':'可在当前窗口调用','terminal_required':'仅终端可用，请复制帮助命令',
                 'missing_dependency':'缺少 '+info['requires'],'check_installation':'需检查安装'}
        lines = [state[info['status']]+'    ·    '+info['check'],'.\\xy.cmd '+item['help'][3:]]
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
