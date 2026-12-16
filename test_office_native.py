"""Offline validation. Never launch real office programs here."""
import json
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from desktop.office_native import validate, preflight, rectangle, sheet_data, check_sheet, check_ppt
from trial_native import CASES, fixture
from xy import request


class NativeTests(unittest.TestCase):
    def test_matrix(self):
        for family,cases in CASES.items():
            for op,p in cases:
                validate(family,op,dict(p))
                info = request(['office',family,'native',op,'--help'])
                self.assertIn('--backend',info['options'])
                self.assertIn('--visible',info['options'])
                self.assertEqual('--dst' in info['options'],op!='read')
                self.assertTrue(all('--'+k in info['options'] for k in p))

    def test_numeric_locale(self):
        from desktop.office_native import numeric_pattern
        self.assertEqual(numeric_pattern('[$-409]0.00%'),'0.00%')
        for other in ('0.0%','0.00','[$USD-409]0.00%'):
            self.assertNotEqual(numeric_pattern(other),'0.00%')

    def test_bounds(self):
        for ref in ('A0','B2:A1','A1:A10001','XFE1','A1048577','A1:B2:C3','A1:'):
            with self.assertRaises(ValueError):
                rectangle(ref)
        for op,p in [('write',dict(range='A1',values='[["=1+2"]]')),
                     ('write',dict(range='A1:B1',values='[[1]]')),
                     ('formula',dict(range='B3',formula='=SUM(B1:B3)')),
                     ('formula',dict(range='B3',formula='=NOW()')),
                     ('rename',dict(name='a/b')),
                     ('sort',dict(range='A1:A2',order='asc',column='2'))]:
            with self.assertRaises(ValueError):
                validate('sheet',op,p)

    def test_no_external(self):
        with TemporaryDirectory() as temp:
            p = Path(temp)/'bad.xlsx'
            for name,data in [('xl/vbaProject.bin',''),('xl/_rels/workbook.xml.rels',
                              '<Relationships><Item TargetMode="External"/></Relationships>')]:
                with ZipFile(p,'w') as z:
                    z.writestr(name,data)
                with self.assertRaises(ValueError):
                    preflight(p)

    def test_existing_output_timeout_and_no_fallback(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            fixture(root)
            args = ['office','sheet','native','write','--root',temp,'--src','data.xlsx',
                    '--range','A2','--values','[["change"]]','--backend','microsoft','--dst']
            with patch('desktop.office_native.subprocess.run') as run:
                for dest in ('data.xlsx','../bad.xlsx','bad.pptx'):
                    self.assertEqual(request(args+[dest])['status'],'error')
                self.assertEqual(request(args+['out.xlsx','--visible','bad'])['status'],'error')
                run.assert_not_called()
                run.side_effect = TimeoutExpired('worker',45)
                self.assertEqual(request(args+['out.xlsx'])['reason'],'timeout')
                run.assert_called_once()
                self.assertFalse(json.loads(run.call_args.kwargs['input'])['visible'])
                run.side_effect = None
                run.return_value = CompletedProcess([],0,b'{"version":"dummy"}')
                self.assertEqual(request(args+['out.xlsx','--visible','yes'])['status'],'unverified')
                self.assertTrue(json.loads(run.call_args.kwargs['input'])['visible'])
                self.assertFalse((root/'out.xlsx').exists())

    def test_verification(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            fixture(root)
            path = root/'data.xlsx'
            _,before,_ = sheet_data(path,dict(sheet=1))
            self.assertTrue(check_sheet(path,'write',dict(sheet=1,range='B2',values=[[12]]),before))
            self.assertFalse(check_sheet(path,'write',dict(sheet=1,range='B2',values=[[24]]),before))
            p = dict(slide=1,shape='Headline',text='Quarterly')
            self.assertTrue(check_ppt(root/'deck.pptx','text',p,2))
            self.assertFalse(check_ppt(root/'deck.pptx','text',dict(p,text='wrong'),2))
