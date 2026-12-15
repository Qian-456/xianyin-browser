"""No native programs are opened by these tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from desktop import app_launch,launcher
from desktop.wps_intent import parse


class NativeLaunch(TestCase):
    def test_installed_names(self):
        programs = {
            'wps':'WPS Office','LibreOffice':'LibreOffice 26.8','Markdown':'Markdown编辑器(Plus版)',
            '360压缩':'360压缩','毒霸看图':'毒霸看图','Chrome':'Google Chrome','Edge':'Microsoft Edge',
            '360浏览器':'360安全浏览器','网址导航':'网址导航','豆包':'豆包','得到大脑':'得到大脑',
            'B站':'哔哩哔哩','微信':'微信','企业微信':'企业微信','QQ':'QQ',
        }
        with TemporaryDirectory() as folder, patch('os.startfile') as shell:
            root = Path(folder)
            for stem in programs.values():
                (root/(stem+'.lnk')).touch()
            with patch.object(launcher,'desktop_dirs',return_value=[root]):
                for name,stem in programs.items():
                    self.assertEqual(launcher.command('帮我打开'+name),'打开 '+name)
                    item = app_launch.shortcut(name,[root])
                    self.assertEqual(item.stem,stem)
                    app_launch.launch(item,lambda:False)
                    shell.assert_called_with(str(item))
                self.assertIsNone(launcher.command('打开微'))
                self.assertIsNone(launcher.command('打开../微信'))
                self.assertIsNone(launcher.command('打开 https://example.com'))
                self.assertEqual(shell.call_count,15)

    def test_routes(self):
        self.assertTrue(parse('打开 WPS').home)
        self.assertFalse(parse('启动 WPS 文字').home)
        self.assertFalse(parse('打开 WPS，然后新建文档').home)

    def test_native_splash_counts_before_main_window(self):
        with patch('os.startfile') as shell, patch.object(app_launch,'native') as n, \
             patch.object(app_launch,'belongs',return_value=True), \
             patch.object(app_launch,'exposed',side_effect=[False,True]):
            n.windows.return_value=[1,2]
            n.cls.side_effect=['OpusApp','KHostSplashShow']
            link = Path('WPS Office.lnk')
            self.assertIn('加载页',app_launch.launch(link,lambda:False,Path('app')))
            shell.assert_called_once_with(str(link))

    def test_cancelled(self):
        with patch('os.startfile') as shell:
            app_launch.launch(Path('WPS Office.lnk'),lambda:True)
            shell.assert_not_called()
