"""Non-modal, explicitly expanded one-shot approval. Never focus or select a tab."""
from PySide6.QtCore import QLocale, Signal
from PySide6.QtWidgets import (QFrame, QVBoxLayout, QHBoxLayout, QPlainTextEdit,
                               QPushButton, QDialogButtonBox)


def english(settings):
    default = 'zh' if QLocale.system().language()==QLocale.Chinese else 'en'
    if settings is None:return default=="en"
    return settings.value('web_share_language', default)=='en'


def message(settings, status):
    messages = {
        'pending': ('网页共享待确认 · 尚未发送', 'Page sharing pending · Nothing sent'),
        'ok': ('已发送本次快照', 'Snapshot sent once'),
        'denied': ('本次未共享网页内容', 'Page not shared'),
        'expired': ('共享请求已过期，未发送', 'Request expired · Nothing sent'),
    }
    return messages.get(status,messages['denied'])[int(english(settings))]


class ShareBar(QFrame):
    language_changed=Signal()
    def __init__(self,assistant,provider,text):
        super().__init__(assistant)
        self.setObjectName('webApproval')
        self.settings=assistant.s
        self.provider=provider
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,2,0,2)
        row=QHBoxLayout()
        row.setSpacing(5)
        layout.addLayout(row)
        self.review=QPushButton()
        self.review.setObjectName('chip')
        self.review.setCheckable(True)
        self.language=QPushButton()
        self.language.setObjectName('chip')
        self.decline=QPushButton()
        self.decline.setObjectName('chip')
        for button in (self.review,self.language,self.decline):
            button.setAutoDefault(False)
            row.addWidget(button)
        row.setStretch(0,1)
        self.area=QPlainTextEdit()
        self.area.setReadOnly(True)
        self.area.setPlainText(text)
        self.area.setMaximumHeight(116)
        layout.addWidget(self.area)
        self.buttons=QDialogButtonBox(QDialogButtonBox.Yes|QDialogButtonBox.No)
        layout.addWidget(self.buttons)
        self.decline.clicked.connect(lambda:self.buttons.rejected.emit())
        self.review.toggled.connect(self.render)
        self.language.clicked.connect(self.switch_language)
        self.render()

    def switch_language(self):
        self.settings.setValue('web_share_language','zh' if english(self.settings) else 'en')
        self.render()
        self.language_changed.emit()

    def render(self):
        en=english(self.settings)
        expanded=self.review.isChecked()
        name=self.provider if en or self.provider!='Qwen' else '千问'
        action=('Hide' if expanded else 'Review') if en else ('收起预览' if expanded else '查看共享内容')
        self.review.setText(f'{action} · {name}')
        self.review.setToolTip(message(self.settings,'pending'))
        self.language.setText('中文' if en else 'English')
        self.decline.setText('Cancel' if en else '取消')
        self.decline.setVisible(not expanded)
        self.area.setAccessibleName('Page preview' if en else '共享预览')
        self.area.setVisible(expanded)
        self.buttons.setVisible(expanded)
        self.buttons.button(QDialogButtonBox.Yes).setText(f'Send once to {name}' if en else f'仅本次发给{name}')
        self.buttons.button(QDialogButtonBox.No).setText('Cancel' if en else '取消')
