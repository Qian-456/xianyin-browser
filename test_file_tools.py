import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from desktop.file_tools import notes,media,pack,inspect_zip


class Tools(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.md=self.root/'todo.md'
        self.md.write_text('# 本周\n- [ ] 整理\n~~~\n- [ ] skip\n~~~\n- [x] 发布',encoding='utf8')

    def test_notes(self):
        s=notes(self.md)
        self.assertIn('已完成 1 · 待办 1',s)
        self.assertNotIn('skip',s)

    def test_zip(self):
        target=self.root/'a.zip'
        self.assertIn('CRC',pack([self.md],target))
        with ZipFile(target) as z:
            self.assertEqual(z.read(self.md.name),self.md.read_bytes())
        with self.assertRaises(FileExistsError):
            pack([self.md],target)
        with self.assertRaises(ValueError):
            pack([self.md,self.md],self.root/'b.zip')
        with self.assertRaises(InterruptedError):
            pack([self.md],self.root/'b.zip',lambda:True)
        self.assertFalse((self.root/'b.zip').exists())

    def test_image(self):
        from PIL import Image
        test=self.root/'img.png'
        Image.new('RGB',(480,240)).save(test)
        self.assertIn('480×240',media(test))

    def test_crc(self):
        out=self.root/'broken.zip'
        with ZipFile(out,'x') as z:
            z.writestr('fake','ORIGINAL')
        out.write_bytes(out.read_bytes().replace(b'ORIGINAL',b'MODIFIED'))
        from zipfile import BadZipFile
        with self.assertRaises(BadZipFile):
            inspect_zip(out)


if __name__=='__main__':
    unittest.main()
