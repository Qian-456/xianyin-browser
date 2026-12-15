from pathlib import Path
import unittest
from unittest.mock import patch
from desktop import interfaces as api
from desktop.features import parse,Request
from desktop.feature_run import perform,describe


class Interfaces(unittest.TestCase):
    def tearDown(self):
        api.compile_manifest.cache_clear()

    def test_minimal_command(self):
        self.assertEqual(parse('查看 WPS 的接口'),Request('WPS','查询','接口'))
        self.assertEqual(parse('查看QQ版本'),Request('QQ','查询','版本'))
        self.assertIsNone(parse('执行微信接口'))
        self.assertIsNone(parse('打开QQ的接口'))
        self.assertEqual(parse('查看WPS功能').action,'列出')

    def test_associations_are_data(self):
        self.assertEqual(api.command_exe(r'"C:\App A\View.exe" --verb "%1"'),Path(r'C:\App A\View.exe'))
        self.assertIsNone(api.command_exe(r'"\\host\app.exe" "%1"'))
        self.assertIsNone(api.command_exe('open abc'))
        self.assertIsNone(api.command_exe('view.exe'))

    def test_manifest_and_bounded_cache(self):
        exe = Path('test.exe')
        with patch.object(api,'version',return_value='1.0'),patch.object(api,'bindings',
                return_value=({exe:{'myproto'}},{exe:{'.zip','.untrusted'}})) as scan:
            m = api.compile_manifest('360压缩',exe,1,1)
            self.assertEqual(m.get('打开.zip').access,'open')
            self.assertIsNone(m.get('打开.untrusted'))
            self.assertEqual(m.protocols,('myproto',))
            self.assertIsNone(m.get('myproto'))
            self.assertIs(api.compile_manifest('360压缩',exe,1,1),m)
            api.compile_manifest('360压缩',exe,2,1)
            self.assertEqual(scan.call_count,2)
            with patch.object(api,'discover',return_value=m):
                req = parse('查看360压缩的接口')
                self.assertIn('打开.zip',describe(req,perform(req,lambda:False)))

    def test_handoff_is_not_native(self):
        self.assertEqual(perform(parse('查看网址导航的接口'),lambda:False),['launcher'])
        self.assertEqual(perform(parse('查看微信的接口'),lambda:True),['stopped'])


    def test_no_overwrite_or_fake_outputs(self):
        from desktop import direct
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/'target.pdf'
            p.write_bytes(b'not-pdf'*80)
            self.assertFalse(direct.valid_export(p,'pdf'))
            with self.assertRaises(ValueError):
                direct.convert(Path(td)/'x.odt',p)
            self.assertEqual(p.read_bytes(),b'not-pdf'*80)
            with self.assertRaises(ValueError):
                direct.source_file(p,{'.zip'})

    def test_no_guessing_protocol(self):
        from desktop import direct
        with self.assertRaises(ValueError):
            direct.require('网址导航','设置','page')


    def test_file_intent(self):
        self.assertEqual(parse('用 Markdown 打开文件'),Request('Markdown','文件接口','打开文件'))
        self.assertEqual(parse('用LibreOffice导出PDF'),Request('LibreOffice','文件接口','导出pdf'))
        self.assertIsNone(parse('用微信导出PDF'))
        self.assertIsNone(parse('用Chrome打开文件 secret.txt'))

    def test_session_reuses_server_but_not_documents(self):
        from desktop import direct
        from unittest.mock import Mock
        session = direct.OfficeSession()
        book = Mock(Version='1')
        group = book.Workbooks
        group.Count=0
        def new_doc():
            group.Count+=1
            return Mock()
        group.Add.side_effect = new_doc
        try:
            with patch.object(direct,'require'),patch('win32com.client.DispatchEx',return_value=book) as spawn:
                a = session.create('表格')[1]
                b = session.create('表格')[1]
                self.assertIsNot(a,b)
                self.assertEqual(spawn.call_count,1)
                self.assertEqual(group.Count,2)
                session.create('表格',stop=lambda:True)
                self.assertEqual(group.Count,2)
        finally:
            session.close()

    def test_window_capabilities_require_real_style(self):
        from desktop import platform_actions as pa
        with patch.object(pa.native.u,'IsWindowEnabled',return_value=True), \
             patch.object(pa.native.u,'IsWindowVisible',return_value=True), \
             patch.object(pa.native.u,'GetWindowLongW',return_value=0x20000):
            self.assertEqual(pa.supported(1),('最小化',))
            self.assertEqual(pa.supported(None),())

    def test_layer_released_on_failure(self):
        from desktop import platform_actions as pa
        with patch.object(pa.native,'pid',return_value=1), \
             patch.object(pa.native.u,'IsWindowEnabled',return_value=True), \
             patch.object(pa.native.u,'GetWindowLongW',return_value=0), \
             patch.object(pa.native.u,'SetWindowPos',return_value=1) as place:
            with self.assertRaises(ValueError):
                with pa.front_layer((3,1)):
                    raise ValueError('cancel')
            self.assertEqual([c.args[1] for c in place.call_args_list],[-1,-2])
