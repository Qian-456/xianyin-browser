"""Offline cross-branch checks. No live documents, recording or network."""
import unittest
from unittest.mock import Mock
from xy import request
from xy_catalog import COMMANDS,describe
from xy_search import search


class Combined(unittest.TestCase):
    def test_discovery_and_help(self):
        for path in COMMANDS:
            with self.subTest(path=path):
                self.assertEqual(search([path])['items'][0]['path'],path)
                self.assertEqual(request(path.split('.')+['--help'])['path'],path)
                self.assertIn(describe(path,True)['status'],
                              ('ready','check_installation','missing_dependency','terminal_required'))

    def test_permissions(self):
        for argv in (['office','session','--root','.','--backend','wps'],
                     ['assistant','chrome','talk']):
            self.assertEqual(request(argv,object())['reason'],'terminal_required')
        self.assertEqual(describe('web.guide.scan',False)['status'],'session_required')

    def test_units(self):
        def hint(path,flag):
            return describe(path,False)['options']['--'+flag]['hint']
        self.assertIn('序号',hint('office.sheet.native.read','sheet'))
        self.assertIn('表名',hint('office.sheet.xlsx.range','sheet'))
        self.assertIn('毫米',hint('office.ppt.layout.textbox','x'))
        self.assertIn('磅',hint('office.ppt.native.move','x'))

    def test_notice_cannot_open(self):
        from PySide6.QtCore import QCoreApplication
        from qwen_live import Live
        from stream_dispatch import Stream
        app=QCoreApplication.instance() or QCoreApplication([])
        for fast in (True,False):
            q=Live()
            q.stream=Stream(q) if fast else None
            q.active=True
            q.notice_only=True
            q.output=Mock()
            action=Mock()
            q.navigate.connect(action)
            q.handle_event(dict(type='response.created',response=dict(id='notice')))
            item=dict(type='function_call',name='browser_open',call_id='call',id='item')
            q.handle_event(dict(type='response.output_item.added',response_id='notice',output_index=0,item=item.copy()))
            item['arguments']='{"target":"https://example.com"}'
            q.handle_event(dict(type='response.function_call_arguments.done',response_id='notice',
                                output_index=0,item_id='item',call_id='call',name=item['name'],arguments=item['arguments']))
            q.handle_event(dict(type='response.done',response=dict(id='notice',output=[item])))
            action.assert_not_called()
            q.output.assert_called_once_with('call',dict(status='denied'))
