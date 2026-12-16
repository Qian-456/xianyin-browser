"""Explicit command selection for the desktop finder. Never parse shell input."""
import json
from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit,
                               QMessageBox,QVBoxLayout)
from xy_catalog import describe


def arguments(parent,path):
    info = describe(path,True)
    if info['status'] not in ('ready','check_installation'):
        return
    dialog = QDialog(parent)
    dialog.setWindowTitle(info['title'])
    dialog.setMinimumWidth(565)
    box = QVBoxLayout(dialog)
    box.addWidget(QLabel(path))
    box.addWidget(QLabel(info['check']))
    form = QFormLayout()
    box.addLayout(form)
    fields = {}
    for flag,spec in info['options'].items():
        edit = QLineEdit()
        edit.setPlaceholderText(spec['hint'])
        edit.setToolTip(spec['hint'])
        form.addRow(flag+(' *' if spec['required'] else ''),edit)
        fields[flag] = edit
        if parent.prefill and path==parent.prefill[1]:
            edit.setText(parent.prefill[2].get(flag,''))
    buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('下一步')
    buttons.button(QDialogButtonBox.Cancel).setText('取消')
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    box.addWidget(buttons)
    def validate():
        buttons.button(QDialogButtonBox.Ok).setEnabled(all(
            edit.text().strip() or not info['options'][flag]['required'] for flag,edit in fields.items()))
    for edit in fields.values():
        edit.textChanged.connect(validate)
    validate()
    if dialog.exec()!=QDialog.Accepted:
        return
    params = {flag:edit.text() for flag,edit in fields.items() if edit.text().strip()}
    confirm = QMessageBox(parent)
    confirm.setWindowTitle('确认执行')
    confirm.setTextFormat(Qt.PlainText)
    confirm.setText(info['title']+'\n'+path+'\n'+info['check']+'\n'+json.dumps(params,ensure_ascii=False,indent=2))
    confirm.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
    confirm.setDefaultButton(QMessageBox.No)
    if confirm.exec()==QMessageBox.Yes:
        return path.split('.')+[k+'='+v for k,v in params.items()]


class Runner(QDialog):
    finished_command = Signal(int,object)

    def __init__(self,parent):
        super().__init__(parent)
        self.generation = 0
        self.running = False
        self.worker = None
        self.selected_token = None
        self.finished_command.connect(self.received,Qt.QueuedConnection)

    def execute_selected(self):
        from xy import request
        from xy_session import Terminal
        index = self.results.currentRow()
        if self.running or index<0:
            return
        w = self.parent()
        path = self.rows[index]['path']
        gen,view = w.gen,w.web
        self.plan_id += 1
        proposal = self.prefill
        argv = arguments(self,path)
        if not argv:
            return
        if proposal:
            try:
                proposal[0].check()
            except (OSError,ValueError):
                self.details.setPlainText('文件已变化，未执行。')
                return
        if proposal is not self.prefill or gen!=w.gen or view is not w.web or not self.isVisible():
            self.details.setPlainText('窗口已变化，未执行。')
            return
        if self.worker is None:
            self.worker = Terminal(self)
        self.generation += 1
        token = self.generation
        self.selected_token = token
        self.running = True
        self.go.setEnabled(False)
        self.details.setPlainText('处理中…')
        def reply(data):
            self.finished_command.emit(token,data)
        result = request(argv,w,reply,self.worker.submit)
        if result is not None:
            if result.get('status')=='requested' and getattr(w,'cli_pending',None):
                self.details.setPlainText('已请求，等待回读。')
            else:
                self.received(token,result)

    def received(self,token,result):
        if token!=self.generation:
            return
        self.running = False
        if self.selected_token==token and self.isVisible():
            self.details.setPlainText(json.dumps(result,ensure_ascii=False,indent=2,default=str)[:12000])
            if self.prefill and result.get('status') in ('error','invalid_arguments'):
                from xy_planner import diagnosis
                plan,key,_ = self.prefill
                self.prefill = None
                try:
                    plan.reject(key,diagnosis(result))
                    self.repair = plan
                    self.plan_button.setText('根据错误重新规划')
                except (OSError,ValueError):
                    self.details.appendPlainText('请重新输入任务。')
        self.refresh_button()

    def refresh_button(self):
        i = self.results.currentRow()
        available = i>=0 and describe(self.rows[i]['path'],True)['status'] in ('ready','check_installation')
        self.go.setEnabled(bool(available and not self.running))

    def hideEvent(self,event):
        self.selected_token = None
        self.select(self.results.currentRow())
        super().hideEvent(event)
