"""Real local LibreOffice, isolated profile, no user documents."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from desktop import office, slides
from desktop.service import describe_file, edit_copy


class LibreOffice(unittest.TestCase):
    def test_round_trip(self):
        binary = Path(os.environ['ProgramFiles'])/'LibreOffice/program/soffice.com'
        if not binary.exists():
            self.skipTest('LibreOffice not installed')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for extension, dest in [('odt','txt:Text (encoded):UTF8'),('ods','csv'),('pptx','pdf')]:
                with self.subTest(ext=extension):
                    src = root/('demo.'+extension)
                    if extension=='pptx':
                        slides.create_demo(src,[('Status','Blue Harbor'),('Notes','OK')])
                    else:
                        office.create_sample(src)
                    old = src.read_bytes()
                    out = edit_copy(src,'Blue Harbor','Red Bay')
                    self.assertEqual(src.read_bytes(),old)
                    self.assertIn('Red Bay',describe_file(out))
                    run = subprocess.run([str(binary),'-env:UserInstallation='+(root/'profile').as_uri(),
                        '--headless','--norestore','--convert-to',dest,'--outdir',tmp,str(out)],
                        capture_output=True,timeout=100)
                    self.assertEqual(run.returncode,0)
                    data = out.with_suffix('.'+dest.split(':')[0]).read_bytes()
                    if extension=='pptx':
                        self.assertTrue(data.startswith(b'%PDF-'))
                    else:
                        self.assertIn(b'Red Bay',data)
                        self.assertNotIn(b'Blue Harbor',data)
                        self.assertIn(b'pending' if extension=='odt' else b'Green Valley', data)
                    print("LibreOffice",extension,len(data),"bytes OK",flush=True)


if __name__=='__main__':
    unittest.main()
