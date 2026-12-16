"""Synthetic file fixtures, independent of desktop profiles."""
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from xy import request


class AppTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def call(self, key, expected='verified', **args):
        argv = key.split('.') + ['--root', str(self.root)]
        for name, value in args.items():
            argv.extend(['--'+name, value])
        result = request(argv)
        self.assertEqual(result['status'], expected, result)
        return result

    def test_coverage(self):
        cmd = ['assistant','apps','coverage']
        data = request(cmd)['data']
        self.assertEqual(len(data), 8)
        for row in data.values():
            self.assertTrue(row['local'] and row['gaps'])
        self.assertEqual(request(cmd+['--app','vs_code'])['data']['VS Code'], data['VS Code'])
        self.assertEqual(request(cmd+['--app','unknown'])['status'], 'error')

    def test_vlc(self):
        src = self.root/'vlcrc'
        raw = b'[core]\r\n#fullscreen=0\r\nvolume=5\r\n'
        src.write_bytes(raw)
        args = dict(src='vlcrc', dst='vlcrc-new', field='fullscreen', value='1')
        self.call('file.settings.vlc', **args)
        self.assertEqual(src.read_bytes(), raw)
        self.assertEqual((self.root/'vlcrc-new').read_bytes(), raw.replace(b'#fullscreen=0', b'fullscreen=1'))
        self.call('file.settings.vlc', 'error', **args)
        src.write_bytes(raw*2)
        self.call('file.settings.vlc', 'error', **dict(args, dst='vlcrc-other'))

    def test_editor(self):
        src = self.root/'settings.json'
        src.write_text('{"extra":5}')
        args = dict(src=src.name, dst='out.json', field='editor.wordWrap', value='on')
        self.call('file.settings.vscode', **args)
        self.assertEqual(json.loads((self.root/'out.json').read_text()), {'extra':5,'editor.wordWrap':'on'})
        self.call('file.settings.vscode', 'error', **dict(args, dst='x.json', field='unknown'))
        src.write_text('{"x":1,"x":2}')
        self.call('file.settings.vscode', 'error', **dict(args, dst='x.json'))
        self.assertFalse((self.root/'x.json').exists())

    def test_mail(self):
        names = ['a.eml','b.eml']
        for name in names:
            (self.root/name).write_bytes(b'Subject: '+name.encode())
        self.call('file.mail.backup', files=json.dumps(names), dst='out.zip')
        with ZipFile(self.root/'out.zip') as z:
            self.assertEqual(z.namelist(), names)
            for name in names:
                self.assertEqual(z.read(name), (self.root/name).read_bytes())
        for bad in [['../a.eml'], names*2, ['out.zip']]:
            self.call('file.mail.backup', 'error', files=json.dumps(bad), dst='bad.zip')
        self.assertFalse((self.root/'bad.zip').exists())

    def test_image(self):
        from PIL import Image
        Image.new('RGBA',(20,10),'red').save(self.root/'in.png')
        args = dict(src='in.png', dst='out.png')
        self.call('media.image.resize','error',width='0',**args)
        self.call('media.image.resize',width='8',**args)
        with Image.open(self.root/'out.png') as im:
            self.assertEqual(im.size,(8,4))
            self.assertEqual(im.getpixel((0,0)),(255,0,0,255))
