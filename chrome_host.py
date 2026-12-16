"""Chrome Native Messaging protocol, one approved snapshot per invocation."""
import json,os,struct,sys
from PySide6.QtCore import QCoreApplication
from PySide6.QtNetwork import QLocalSocket
from chrome_reader import NAME,validate

def forward(stream):
    size,=struct.unpack('=I',stream.read(4))
    if not 0<size<=8191:raise ValueError()
    data=stream.read(size)
    if len(data)!=size:raise ValueError()
    text=validate(data)
    sock=QLocalSocket()
    sock.connectToServer(NAME)
    if not sock.waitForConnected(1500):return False
    sock.write(json.dumps(dict(structure=text),ensure_ascii=False).encode()+b'\n')
    while not sock.canReadLine():
        if not sock.waitForReadyRead(46000):return False
    return json.loads(bytes(sock.readLine()))

if __name__=='__main__':
    if sys.platform=='win32':
        import msvcrt
        for stream in (sys.stdin,sys.stdout):
            msvcrt.setmode(stream.fileno(),os.O_BINARY)
    app=QCoreApplication([])
    try:cmd=forward(sys.stdin.buffer)
    except (ValueError,struct.error,RecursionError):cmd=False
    body=json.dumps(dict(command=cmd)).encode()
    sys.stdout.buffer.write(struct.pack('=I',len(body))+body)
    sys.stdout.buffer.flush()
