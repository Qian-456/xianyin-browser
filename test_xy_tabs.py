"""Synthetic UIA fixtures. Never launch Chrome or contact Gmail."""
import io
import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
from xy import request
import xy_tabs as t

DATA = dict(recipient='经理',subject='合成验收',body='测试正文')
BASE = 'https://mail.google.com/mail/u/0/#drafts'


class Node:
    def __init__(self,name='',cls='',value='',children=None):
        self.name = name
        self.element_info = NS(class_name=cls,element=Mock())
        self.children = children or {}
        self.iface_value = NS(CurrentValue=value,SetValue=self.set_value)
        self.iface_invoke = Mock()
        self.iface_selection_item = Mock()
        self.iface_text = Mock()

    def set_value(self,text):
        self.iface_value.CurrentValue = text
        self.name = text

    def window_text(self):
        return self.name

    def descendants(self,control_type):
        return self.children.get(control_type,[])


class Tabs(unittest.TestCase):
    def setUp(self):
        self.sub = Node('主题','aoT')
        self.body = Node('', 'editable text','\n')
        self.address = Node('发送至收件人')
        self.close = Node('保存并关闭')
        self.send = Node('发送')
        self.editor = Node(children={'Edit':[self.sub,self.body],'ComboBox':[self.address],
                                     'Button':[self.close,self.send]})
        self.doc = Node(value=BASE,children={'Window':[self.editor]})
        self.win = Mock(handle=42)
        for p in (patch.object(t,'document',return_value=self.doc),
                  patch.object(t,'windows',return_value=[self.win])):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.send.iface_invoke.Invoke.assert_not_called()

    def cli(self,*args):
        with patch('sys.stdin',io.StringIO(json.dumps(DATA))):
            return request(['assistant','chrome',*args,'--window','42'])

    def test_current_host_required(self):
        self.doc.iface_text.DocumentRange.GetText.return_value='abc\n合成验收'
        self.assertEqual(self.cli('read','--host','example.org','--confirm','READ')['status'],'blocked')
        self.assertEqual(self.cli('read','--host','mail.google.com','--confirm','no')['status'],'blocked')
        self.doc.iface_text.DocumentRange.GetText.assert_not_called()
        r=self.cli('read','--host','mail.google.com','--confirm','READ','--query','合成')
        self.assertEqual(r['text'],'合成验收')

    def test_lookalike(self):
        for url in ('http://mail.google.com/mail/u/0/', 'https://mail.google.com.invalid/mail/u/0/'):
            self.doc.set_value(url)
            self.assertEqual(self.cli('write','--confirm','DRAFT')['status'],'blocked')

    def test_no_write_without_approval(self):
        self.assertEqual(self.cli('write','--confirm','no')['status'],'blocked')
        self.assertEqual(t.value(self.sub),'')

    def test_reject_recipient(self):
        self.address.iface_value.CurrentValue='person@example.org'
        self.assertEqual(self.cli('write','--confirm','DRAFT')['status'],'blocked')

    def test_dont_overwrite(self):
        self.body.set_value('original')
        self.assertEqual(self.cli('write','--confirm','DRAFT')['status'],'blocked')
        self.assertEqual(t.value(self.body),'original')

    def test_two_editors(self):
        self.doc.children['Window'].append(Node())
        self.assertEqual(self.cli('write','--confirm','DRAFT')['status'],'blocked')

    def test_renamed_subject_and_collapsed_to(self):
        self.editor.children.update(ComboBox=[],Text=[Node('收件人')])
        self.assertEqual(self.cli('write','--confirm','DRAFT')['status'],'local_match')
        self.assertEqual(self.cli('check','--confirm','DRAFT')['status'],'verified')
        self.body.set_value('changed')
        self.assertEqual(self.cli('save','--confirm','DRAFT')['status'],'unverified')
        self.close.iface_invoke.Invoke.assert_not_called()

    def test_state_change(self):
        with patch.object(t,'identity',return_value=('other','/mail/u/1/')):
            with self.assertRaises(t.Blocked):
                t.workflow(self.win,('first','/mail/u/0/'),DATA,'DRAFT')

    def test_reject_same_title(self):
        link=Node('合成验收\xa0-\xa0正文','xS')
        self.doc.children.update(Window=[],Hyperlink=[link,link])
        self.assertEqual(self.cli('reopen','--confirm','DRAFT')['status'],'blocked')
        link.iface_invoke.Invoke.assert_not_called()

    def test_stale_selection(self):
        tab=Node('new','Tab')
        with patch.object(t,'tabs',return_value=[tab]):
            self.assertEqual(self.cli('select','--index','0','--title','old')['status'],'blocked')
        tab.iface_selection_item.Select.assert_not_called()

    def test_full_flow(self):
        compose=Node('写邮件')
        link=Node('合成验收\xa0-\xa0测试正文','xS')
        self.doc.children.update(Window=[],Button=[compose])
        compose.iface_invoke.Invoke.side_effect=lambda:self.doc.children.update(Window=[self.editor])
        self.close.iface_invoke.Invoke.side_effect=lambda:self.doc.children.update(Window=[],Hyperlink=[link])
        link.iface_invoke.Invoke.side_effect=lambda:self.doc.children.update(Window=[self.editor])
        with patch.object(t,'identity',return_value='first'):
            result=t.workflow(self.win,'first',DATA,'DRAFT')
        self.assertTrue(result['reopened'] and result['subject'] and result['body'])
        self.close.iface_invoke.Invoke.assert_called_once()
        compose.iface_invoke.Invoke.assert_called_once()
        link.iface_invoke.Invoke.assert_called_once()

    def test_voice_approval(self):
        import xy_chrome as c
        def replay(capture,activate):
            activate()
            return 'preview',NS(draft=DATA,action_ms=123)
        with patch.object(c,'executable',return_value='chrome.exe'),patch('sys.stdin'), \
             patch('sys.stderr'),patch.object(c,'run_turn',side_effect=replay), \
             patch.object(t,'identity',return_value='first'),patch.object(t,'workflow') as run:
            with patch.object(c,'prompt',side_effect=['','cancel']):
                self.assertEqual(c.voice(42)['status'],'cancelled')
            run.assert_not_called()
            run.return_value = dict(status='verified')
            with patch.object(c,'prompt',side_effect=['','DRAFT']):
                self.assertEqual(c.voice(42)['status'],'verified')
            run.assert_called_once_with(self.win,'first',DATA,'DRAFT')
