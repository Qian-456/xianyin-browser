import tempfile
from unittest import TestCase,main
from unittest.mock import patch
from pathlib import Path
from desktop import launcher
from desktop.engine import execute,Action
from unittest.mock import Mock


class Local(TestCase):
    def test_commands(self):
        for text in ('打开桌面上的周报','帮我打开桌面的周报','打开电脑桌面上的周报','桌面 打开 周报'):
            self.assertEqual(launcher.command(text),'打开 周报')
        self.assertEqual(launcher.command('打开 Shotcut'),'打开 Shotcut')
        self.assertEqual(launcher.command('打开桌面'),'打开 桌面')
        self.assertIsNone(launcher.command('打开链接 下载'))
        self.assertIsNone(launcher.command('打开 github.com'))

    def test_routes(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            p=root/'周报.txt'
            p.touch()
            (root/'周报二.pdf').touch()
            (root/'周报.exe').touch()
            (root/'资料').mkdir()
            self.assertEqual(launcher.matches('周报',[root]),[p])
            self.assertEqual(len(launcher.matches('周',[root])),2)
            self.assertEqual(launcher.matches('../周报.txt',[root]),[])
            with patch.object(launcher,'desktop_dirs',return_value=[root]),patch('os.startfile') as op:
                launcher.open_local('周报',None,False,lambda _:False)
                op.assert_called_once_with(str(p))
                launcher.open_local('资料',None,False,lambda _:False)
                op.assert_called_with(str(root/'资料'))
                op.reset_mock()
                launcher.open_local('周报',None,True,lambda _:False)
                with patch('PySide6.QtWidgets.QInputDialog.getItem',return_value=('',False)):
                    launcher.open_local('周',None,False,lambda _:True)
                op.assert_not_called()

    def test_application(self):
        with patch('subprocess.Popen') as popen:
            launcher.open_local('Shotcut',None,False,lambda _:False)
            self.assertTrue(popen.call_args.args[0][0].endswith('shotcut.exe'))
            self.assertIsNone(launcher.app_args('cmd'))

    @patch('desktop.engine.native')
    def test_long_write(self,n):
        n.cls.return_value='Notepad'
        rows=['测试'*500,'中文🌏']
        n.read_lines.side_effect=[['a','b','c'],['a',*rows,'c']]
        r=execute(Mock(),Action('hybrid',1,'\n'.join(rows),True),lambda:False)
        self.assertEqual(r.status,'verified')
        n.replace_line.assert_called_once()

if __name__=='__main__':
    main()
