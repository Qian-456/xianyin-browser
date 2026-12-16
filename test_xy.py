"""Synthetic CLI acceptance tests. Never consult benchmark profiles or models."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from xy import request
from xy_catalog import COMMANDS, GROUPS


class CLITests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def cli(self, path, status='verified', **kwargs):
        args = path.split('.') + ['--root',str(self.root)]
        for k,v in kwargs.items():
            args += ['--'+k.replace('_','-'), str(v)]
        res = request(args)
        self.assertEqual(res['status'],status,res)
        return res

    def test_tree(self):
        visited = set()
        def visit(path):
            listing = request(path+['list'])
            self.assertTrue(listing['items'])
            for row in listing['items']:
                self.assertNotIn('.',row['name'])
                child = path + [row['name']]
                key = '.'.join(child)
                self.assertNotIn(key,visited)
                visited.add(key)
                if row['type']=='group':
                    visit(child)
                else:
                    info = request(child+['--help'])
                    self.assertEqual(info['path'], key)
                    self.assertEqual(info,request(['help']+child))
                    self.assertEqual(row['title'],info['title'])
                    self.assertTrue(info['check'])
                    self.assertTrue(all(v['hint'] for v in info['options'].values()))
        visit([])
        self.assertEqual(visited, (set(GROUPS)|set(COMMANDS))-{''})
        self.assertEqual(request(['search'])['status'],'error')
        self.assertEqual(request(['web','page','inspect'])['status'],'blocked')

    def test_entry(self):
        cmd = [sys.executable,'-B','-S',str(Path(__file__).with_name('xy.py'))]
        self.assertEqual(json.loads(subprocess.check_output(cmd+['office','list']))['path'],'office')
        res = subprocess.run(cmd+['office','ppt','edit','title','--help'],capture_output=True)
        self.assertEqual(json.loads(res.stdout)['status'],'missing_dependency')
        old = [sys.executable,'-B',str(Path(__file__).with_name('xianyin_cli.py')),'--root',str(self.root)]
        self.assertEqual(json.loads(subprocess.check_output(old,input=b'{"actions":[]}'))['state'],[])

    def test_ppt(self):
        from pptx import Presentation
        from pptx.util import Inches
        deck = Presentation()
        page = deck.slides.add_slide(deck.slide_layouts[1])
        page.shapes.title.text='Old'
        page.shapes.add_table(1,2,0,0,Inches(2),Inches(1))
        deck.save(str(self.root/'a.pptx'))
        before = (self.root/'a.pptx').read_bytes()
        for name,values in [('title',dict(text='标题',style_from=1)),('content',dict(text='段落')),
                            ('table-row',dict(row=1,values='["甲","乙"]'))]:
            self.cli('office.ppt.edit.'+name,src='a.pptx',dst=name+'.pptx',slide=1,**values)
        self.cli('office.ppt.edit.table-row','error',src='a.pptx',dst='bad.pptx',slide=1,row=1,values='["A"]')
        self.assertFalse((self.root/'bad.pptx').exists())
        self.assertEqual((self.root/'a.pptx').read_bytes(),before)
        self.cli('office.ppt.edit.title','error',src='a.pptx',dst='a.pptx',slide=1,text='x')

    def test_documents(self):
        from desktop import slides,office
        slides.create_demo(self.root/'a.pptx',[['abc','xyz']])
        for path,ext,old in [('ppt.text','pptx','abc'),('sheet.ods','ods','Blue Harbor'),
                             ('doc.odt','odt','Blue Harbor')]:
            if ext!='pptx':
                office.create_sample(self.root/('a.'+ext))
            prefix = 'office.'+path
            self.cli(prefix+'.replace',src='a.'+ext,dst='b.'+ext,old=old,new='new')
            data = self.cli(prefix+'.read','ok',src='b.'+ext)['data']
            self.assertIn('new',str(data))

    def test_table(self):
        from desktop.workbook import create_sample
        create_sample(self.root/'data.csv')
        out = self.cli('office.sheet.report.from-csv',src='data.csv',dst='out.ods',
                       group_by='地区',amount='金额',minimum='100')
        self.assertEqual((out['groups'],out['rows'],out['total']),(2,3,'423.50'))
        data = self.cli('office.sheet.ods.read','ok',src='out.ods')['data']
        self.assertEqual(data['sheets']['汇总'][-1],('合计','3','423.50'))

    def test_files(self):
        self.cli('file.mkdir',dst='a')
        self.cli('file.write-text',dst='a/x.txt',text='hello')
        self.cli('file.copy',src='a/x.txt',dst='y.txt')
        self.cli('file.move',src='y.txt',dst='new.txt')
        self.cli('file.zip.pack',files='["new.txt"]',dst='files.zip')
        self.cli('file.zip.inspect','ok',src='files.zip')
        self.cli('file.copy','error',src='../unsafe.txt',dst='q.txt')
        self.cli('file.write-text','error',dst='new.txt',text='changed')
        self.assertEqual((self.root/'new.txt').read_text(),'hello')
        self.assertEqual(request(['assistant','calc','date','--text','2027-01-01 +7'])['date'],'2027-01-08')

    def test_session_commands(self):
        from xy_session import desktop
        for path, spec in COMMANDS.items():
            if path.startswith('desktop.guide.'):
                # Qt overlay operations bypass the text parser. See check_xy_web.
                continue
            if spec.mode=='session' and path.startswith(('office.','desktop.','file.')):
                args = dict(app='WPS',component='表格',name='abc',text='abc',line=1,index=1,feature='设置')
                p = {opt:args[opt] for opt in spec.options if not opt.endswith('?')}
                with self.subTest(path=path):
                    self.assertIsNotNone(desktop(path,p))

    def test_catalog_matches_document(self):
        lines = Path(__file__).with_name('CLI_CATALOG.md').read_text(encoding='utf8').split('```text')[1:]
        seen = set()
        for block in lines:
            stack = []
            for row in block.split('```')[0].splitlines():
                if not row.strip():
                    continue
                depth = (len(row)-len(row.lstrip()))//2
                names = row.strip().split('  ')[0].split(', ')
                for name in names:
                    stack = stack[:depth]+[name]
                    path = '.'.join(stack)
                    if path not in GROUPS:
                        seen.add(path)
        self.assertEqual(seen,set(COMMANDS))

    def test_shotcut(self):
        from desktop.shotcut import fixture
        fixture(self.root)
        out = self.cli('media.shotcut.build',dst='out.mlt',clips='[["A.avi",0,1]]')
        self.assertEqual(out['timeline'][0]['end_frame'],25)
        self.assertEqual(self.cli('media.shotcut.inspect','ok',src='out.mlt')['data'],out['timeline'])

    def test_export(self):
        import os
        from desktop import office, slides
        if not (Path(os.environ['ProgramFiles'])/'LibreOffice/program/soffice.com').is_file():
            self.skipTest('LibreOffice unavailable')
        for ext,fmt in [('ods','xlsx'),('odt','docx'),('pptx','pdf')]:
            with self.subTest(fmt=fmt):
                path = self.root/('test.'+ext)
                if ext=='pptx':
                    slides.create_demo(path)
                else:
                    office.create_sample(path)
                self.cli('office.export.'+fmt,src=path.name,dst='out.'+fmt)
