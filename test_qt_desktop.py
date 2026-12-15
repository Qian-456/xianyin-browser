"""Offscreen app, synthetic files, mocked pickers/confirmation and transcription."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

def main():
    os.environ['XY_TEST_PROFILE']='XYDesktopRouting'
    from live_web import w,wait
    from desktop import office, slides, shotcut
    from desktop.service import QFileDialog
    a=w.assistant
    d=a.desktop
    def send(cmd):
        a.entry.setText(cmd)
        a.send()
        for _ in range(300):
            wait(25)
            if not d.busy:
                break
        assert not d.busy
    release=Event()
    try:
        wait(600)
        with TemporaryDirectory() as root, patch.object(d,'confirm',return_value=True):
            root=Path(root)
            for ext in ['odt','ods','pptx']:
                src=root/('example.'+ext)
                if ext=='pptx':
                    slides.create_demo(src,[('Title','Blue Harbor')])
                else:
                    office.create_sample(src)
                original=src.read_bytes()
                with patch.object(QFileDialog,'getOpenFileName',return_value=(str(src),'')):
                    send('桌面 文件')
                    assert d.file==src and 'Blue Harbor' in a.log.toPlainText()[-300:]
                send('桌面 副本 Blue Harbor => Red Bay')
                out,=root.glob('example-弦音-*.'+ext)
                from desktop.service import describe_file
                assert 'Red Bay' in describe_file(out) and original==src.read_bytes()
                print(ext,'copy verified')
            shotcut.fixture(root)
            with patch.object(QFileDialog,'getOpenFileNames',return_value=(
                    [str(root/(k+'.avi')) for k in 'CAB'],'')):
                send('桌面 拼接 2')
            project,=root.glob('弦音-*.mlt')
            clips=shotcut.inspect_timeline(project)
            assert [Path(x['source']).stem for x in clips]==list('CAB')
            assert [x['end_frame'] for x in clips]==[50,50,50]
            print('MLT creation verified')
            with patch('desktop.direct.launch_file') as call,patch.object(QFileDialog,'getOpenFileName',return_value=(str(src),'')):
                send('用Markdown打开文件')
                call.assert_called_once_with('Markdown',str(src))
            dest = root/'new.pdf'
            with patch('desktop.direct.convert',return_value=True) as convert,patch.object(QFileDialog,'getOpenFileName',return_value=(str(src),'')),patch.object(QFileDialog,'getSaveFileName',return_value=(str(dest),'')):
                send('用 LibreOffice 导出 PDF')
                assert convert.call_args.args[:2]==(str(src),str(dest))
            print('desktop direct file routes verified')
            from desktop import workbook
            csv=workbook.create_sample(root/'orders.csv')
            report=root/'orders.ods'
            def pick(command,path,expected):
                with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')):
                    send(command)
                assert expected in a.log.toPlainText()[-500:],command
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(report),'')):
                pick('桌面 汇总 地区 金额 100',csv,'423.50')
            md=root/'notes.md'
            md.write_text('# 订单\n- [x] 核对\n- [ ] 客户回访',encoding='utf8')
            pick('桌面 笔记清单',md,'□ 客户回访')
            pick('桌面 媒体检查',root/'A.avi','抽检 3 帧')
            archive=root/'attachments.zip'
            with patch.object(QFileDialog,'getOpenFileNames',return_value=([str(report),str(md)],'')), \
                 patch.object(QFileDialog,'getSaveFileName',return_value=(str(archive),'')):
                send('桌面 打包')
            pick('桌面 验包',archive,'CRC 校验通过')
            print('CSV -> ODS, notes, video and verified ZIP passed')
            d.submit(lambda stop: (release.wait(3),'STALE_REPLY')[1])
            a.spoken('user','停止。')
            assert d.stop.is_set()
            release.set()
            wait(250)
            assert not d.busy and 'STALE_REPLY' not in a.log.toPlainText()
            a.spoken('user','桌面读取。')
            assert '绑定未最小化' in a.log.toPlainText()[-120:]
            with patch.object(d,'confirm',return_value=False):
                a.spoken('user','请打开 WPS。')
                assert '已取消' in a.log.toPlainText()[-100:] and d.writer is None
            assert d.route('打开 WPS，写入测试。',spoken=True).text=='测试。'
            assert d.route('写入测试') is None
            print('transcript dispatch, cancellation, punctuation and stale reply verified')
            import json
            d.cost_file=root/'costs.jsonl'
            with patch('desktop.feature_run.windows',return_value=[(1,1)]),patch('desktop.feature_run.perform',return_value=['listed','新建','视图']) as feature:
                send('查看WPS的功能')
                send('然后查看功能')
                assert feature.call_count==2 and feature.call_args.args[0].app=='WPS'
                send('桌面 成本')
                records=[json.loads(row) for row in d.cost_file.read_text(encoding='utf8').splitlines()]
                assert len(records)==2 and all(r['result']=='listed' for r in records)
                assert '本地操作' in a.log.toPlainText()[-200:]
                assert d.route('搜索天气') is None and d.route('打开设置') is None
            print('basic action context and cost accounting verified')
    finally:
        release.set()
        w.shutdown()


if __name__=='__main__':
    main()
