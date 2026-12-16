"""One explicit Chrome snapshot and one proposed action per connection."""
import json,re
from PySide6.QtNetwork import QLocalServer
from PySide6.QtCore import QTimer

NAME='XianYin.Chrome.Read.v1'
ACTION=re.compile(r'#([a-z0-9]{1,7}-\d{1,2}) (expand|collapse|activate|left|right|up|down)')

def validate(data):
    obj=json.loads(data.decode('utf-8'))
    if not isinstance(obj,dict) or set(obj)!={'structure'}:raise ValueError()
    text=obj['structure']
    if not isinstance(text,str) or not 0<len(text)<=1100:raise ValueError()
    return text

class ChromeReader(QLocalServer):
    def __init__(self,assistant):
        super().__init__(assistant)
        self.assistant=assistant
        self.conn=None
        self.text=''
        self.setSocketOptions(QLocalServer.UserAccessOption)
        self.newConnection.connect(self.accept)

    def enable(self,checked):
        if not checked:
            self.close()
            self.clear()
        elif not self.listen(NAME):
            self.assistant.chrome_enabled.setChecked(False)
            self.assistant.say('Chrome 本地连接不可用，请检查是否已有窗口接收。',speak=False)

    def clear(self):
        conn,self.conn=self.conn,None
        self.text=''
        if conn:conn.disconnectFromServer()

    def propose(self,command):
        if not self.conn or not self.text:return 'stale'
        if not any(row.startswith('#'+command['id']+' ') and command['action'] in row.split()[-1].split('/')
                   for row in self.text.splitlines()):return 'stale'
        self.conn.write(json.dumps(command).encode()+b'\n')
        self.clear()
        return 'awaiting_chrome_confirmation'

    def accept(self):
        conn=self.nextPendingConnection()
        if self.conn or not self.isListening():
            conn.abort()
            conn.deleteLater()
            return
        self.conn=conn
        timer=QTimer(conn,singleShot=True)
        timer.timeout.connect(conn.abort)
        timer.start(45000)
        conn.setReadBufferSize(8193)
        def closed():
            if self.conn is conn:self.clear()
            conn.deleteLater()
        conn.disconnected.connect(closed)
        def read():
            if self.conn is not conn or self.text or conn.bytesAvailable()>8192:return conn.abort()
            if not conn.canReadLine():return
            try:self.text=validate(bytes(conn.readLine()))
            except (ValueError,RecursionError):return conn.abort()
            self.assistant.w.statusBar().showMessage('Chrome 结构已就绪 · 可说「查看 Chrome 页面结构」',10000)
        conn.readyRead.connect(read)
        read()
