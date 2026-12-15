import json,sys,html,subprocess,datetime
def report(rows):
    body=''.join('<tr><td>%02d</td>'%i+''.join('<td>'+html.escape(str(c))+'</td>' for c in r)+'</tr>' for i,r in enumerate(rows,1))
    return """<!doctype html><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'"><title>弦音 · 本地报告</title>
    <style>body{background:radial-gradient(ellipse at top left,#262343,#10111b 66%);color:#eeedff;font:16px Microsoft YaHei UI;min-height:90vh;margin:8%}small{color:#b9abff;letter-spacing:2px}h1{font-size:34px;margin-bottom:8px}p{color:#aaaec5}table{width:100%;margin-top:42px;background:#1b1d2a;border-radius:20px;border-spacing:0;overflow-wrap:anywhere}th,td{text-align:left;padding:20px;border-bottom:1px solid #31313f}th,td:first-child{color:#969bb8;font-weight:400}td:nth-child(3){color:#95ead8}td:last-child{color:#c6b5ff}</style>
    <small>弦音　/　本地报告</small><h1>网页字段汇总</h1><p>"""+datetime.datetime.now().strftime('%Y.%m.%d　%H:%M')+f'　·　{len(rows)} 条通过格式检查的记录</p><table><tr><th>序号<th>记录<th>内容<th>来源</tr>'+body+'</table><p>仅整理当前视口。图像识别结果请与原网页核对。</p>'

def dispatch(method,params):
    if method=='initialize':return dict(protocolVersion='2025-03-26',capabilities={'tools':{}},serverInfo=dict(name='local-report',version='1.0'))
    if method=='tools/list':return dict(tools=[dict(name='report',description='整理为本地 HTML',inputSchema=dict(type='object',properties=dict(rows=dict(type='array',items=dict(type='array',items=dict(type='string')))),required=['rows']))])
    if method=='tools/call' and params['name']=='report':return dict(content=[dict(type='text',text=report(params['arguments']['rows']))])
    raise ValueError()

if '--client' in sys.argv:
    rows=json.load(sys.stdin)
    with subprocess.Popen([sys.executable,'-I',__file__],stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as p:
        def call(i,method,**params):
            msg=dict(jsonrpc='2.0',method=method,params=params)
            if i:msg['id']=i
            p.stdin.write(json.dumps(msg).encode()+b'\n');p.stdin.flush()
            if i:
                reply=json.loads(p.stdout.readline())
                if reply['id']!=i:raise ValueError()
                return reply
        call(1,'initialize',protocolVersion='2025-03-26',capabilities={},clientInfo=dict(name='assistant',version='1'))
        call(None,'notifications/initialized')
        if call(2,'tools/list')['result']['tools'][0]['name']=='report':
            print(json.dumps(call(3,'tools/call',name='report',arguments=dict(rows=rows))))
        p.stdin.close()
else:
    for line in sys.stdin.buffer:
        req=json.loads(line)
        if 'id' not in req:continue
        reply=dict(jsonrpc='2.0',id=req['id'])
        try:reply['result']=dispatch(req['method'],req.get('params',{}))
        except (KeyError,ValueError,TypeError):reply['error']=dict(code=-32602,message='Invalid request')
        print(json.dumps(reply),flush=True)

