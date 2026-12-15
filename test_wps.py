"""WPS routing, content boundaries and safeguards. No Office process needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, patch

from desktop.wps_intent import Plan, parse
from desktop.wps_writer import Writer


class Commands(TestCase):
    def test_open(self):
        for cmd in ['帮我打开wps','请把 WPS 打开。','启动WPS文字','打开 WPS Office！','打开桌面上的WPS']:
            self.assertEqual(parse(cmd),Plan(launch=True,home='文字' not in cmd),cmd)

    def test_sequence(self):
        self.assertEqual(parse('然后新建一份空白文档',True),Plan(create=True))
        self.assertEqual(parse('然后写入：今天开会。',True),Plan(text='今天开会。'))
        self.assertEqual(parse('追加一行“下午复盘”',True),Plan(text='下午复盘',append=True))
        self.assertEqual(parse('再写一行“完成”',True),Plan(text='完成',append=True))
        self.assertEqual(parse('另存为会议纪要.docx',True),Plan(save='会议纪要'))
        self.assertEqual(parse('保存到桌面，命名为周报',True),Plan(save='周报',desktop=True))

    def test_composite(self):
        want = Plan(True,True,'开会，保存为草案。',False,'日报',True)
        self.assertEqual(parse('请帮我打开 WPS，然后新建一个文档，写入“开会，保存为草案。”，保存为日报到桌面'),want)
        self.assertEqual(parse('用wps新建一份文字文档，输入：你好，然后保存为笔记'),Plan(True,True,'你好',False,'笔记'))
        self.assertEqual(parse('打开wps写上“天气晴朗”'),Plan(True,True,'天气晴朗'))

    def test_variants(self):
        self.assertEqual(parse('新建一个WPS文档'),Plan(create=True))
        self.assertEqual(parse('在WPS里写一段话“新的内容”'),Plan(True,True,'新的内容'))
        self.assertEqual(parse('接着写入“下一段”',True),Plan(text='下一段',append=True))
        self.assertEqual(parse('在 WPS 里追加一行“确认”',True),Plan(launch=True,text='确认',append=True))

    def test_no_accidental_route(self):
        for s in ['搜索 WPS','打开 wps.cn','打开 github.com','使用wps.com','新建标签页','保存为周报','输入你好','写入“我”']:
            self.assertIsNone(parse(s),s)
        self.assertIsNone(parse('打开计算器',True))
        self.assertIsNone(parse('搜索会议纪要',True))

    def test_reject_ambiguous_and_unsafe(self):
        for s in ['打开WPS，帮我做报表','打开WPS，写入“没结尾','打开WPS，输入“测试”，发送给小王',
                  '打开WPS，输入','打开WPS，输入“”','打开WPS，写入'+'测'*32001,
                  '打开WPS，新建文档，保存为..\\test','打开WPS，保存为CON','打开WPS，保存为a.exe']:
            self.assertTrue(parse(s).question,s[:80])

    def test_protect_document(self):
        writer = Writer()
        with TemporaryDirectory() as parent:
            folder = Path(parent)
            doc = writer.doc = Mock()
            doc.Content.Text = '手动修改\r'
            with patch('desktop.wps_writer.visible_root',return_value=1):
                self.assertIn('变化',writer.run(Plan(append=True,text='ok'),folder,lambda:False))
                self.assertIn('停止',writer.run(Plan(text='ok'),folder,lambda:True))
                (folder/'周报.docx').write_bytes(b'already here')
                self.assertIn('同名',writer.run(Plan(save='周报'),folder,lambda:False))
                self.assertEqual((folder/'周报.docx').read_bytes(),b'already here')
            doc.Range.assert_not_called()
            doc.SaveAs.assert_not_called()


if __name__=='__main__':
    main()
