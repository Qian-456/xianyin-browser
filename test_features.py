import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from desktop import costs,feature_run as fr
from desktop.features import Request,parse
from desktop.wps_intent import parse as writer
from desktop.feature_probe import canonical


class Basics(TestCase):
    def test_natural(self):
        for text,want in {
            '帮我打开 WPS 表格':Request('WPS','组件','表格'),
            '打开 LibreOffice 演示文稿':Request('LibreOffice','组件','演示'),
            '把微信最大化':Request('微信','最大化'),
            '切换到微信':Request('微信','切换'),
            '在微信里打开通讯录':Request('微信','打开','通讯录'),
            '找到微信的搜索框':Request('微信','找到','搜索框'),
            '查看 WPS 的功能':Request('WPS','列出'),
            '打开 Chrome 的下载记录':Request('Chrome','打开','下载记录'),
            '打开 WPS，然后打开视图':Request('WPS','打开','视图'),
        }.items():
            self.assertEqual(parse(text),want,text)
        self.assertEqual(parse('打开它的设置','Chrome'),Request('Chrome','打开','设置'))
        self.assertEqual(parse('然后查看功能','WPS'),Request('WPS','列出'))

    def test_no_interference(self):
        for text in ('打开 WPS','打开 WPS 文字','打开 WPS 然后新建文档，写入“测试”',
                     '打开微信','输入“你好”','发送消息','打开网页 example.com','打开微信的删除按钮',
                     '打开 Chrome 下载记录，然后删除','打开桌面上的周报','搜索猫'):
            self.assertIsNone(parse(text),text)
        self.assertIsNone(parse('打开设置'))

    def test_labels(self):
        self.assertEqual(canonical('视图(&V)'),'视图')
        self.assertEqual(canonical('Settings…'),'设置')
        self.assertIsNone(canonical('删除设置'))
        self.assertIsNone(canonical('聊天内容'))

    def test_ambiguous(self):
        with patch.object(fr,'windows',return_value=[(1,1),(2,2)]),patch.object(fr,'exposed',return_value=False):
            self.assertEqual(fr.perform(parse('切换到微信'),lambda:False),['ambiguous'])

    def test_safe_page(self):
        with patch.object(fr,'browser_path',return_value=Path('chrome.exe')),patch.object(fr.subprocess,'Popen') as run:
            self.assertEqual(fr.perform(parse('打开Chrome的下载记录'),lambda:False),['requested'])
            run.assert_called_once_with(['chrome.exe','chrome://downloads/'])
            self.assertEqual(fr.perform(parse('打开Chrome的下载记录'),lambda:True),['stopped'])
            self.assertEqual(run.call_count,1)

    def test_costs(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'log.jsonl'
            op=costs.Operation(p,*costs.identify(writer('打开WPS，写入“测试私密内容”，保存为项目甲')))
            with op.bind(),costs.step('test'):
                costs.status('requested')
            self.assertTrue(op.finish())
            self.assertTrue(op.finish())
            raw=p.read_text(encoding='utf8')
            self.assertNotIn('私密',raw)
            self.assertNotIn('项目甲',raw)
            row=json.loads(raw)
            self.assertEqual(row['tool_calls'],1)
            self.assertEqual(row['model_api_usd'],0)
            self.assertEqual(row['result'],'requested')
            self.assertGreaterEqual(row['elapsed_ms'],row['steps'][0]['ms'])
            self.assertIn('WPS',costs.recent(p))
