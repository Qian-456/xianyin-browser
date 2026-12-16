"""Offline CLI checks. No personal profile or network."""
import base64
import unittest
from unittest.mock import Mock,patch
from xy import request
import xy_chrome_web as web


class WebTests(unittest.TestCase):
    def setUp(self):
        self.url='https://example.org/demo'
        self.doc=Mock()
        self.doc.iface_value.CurrentValue=self.url
        self.win=Mock()
        self.win.is_minimized.return_value=False
        for p in (patch.object(web,'selected_window',return_value=self.win),
                  patch.object(web,'document',return_value=self.doc),
                  patch.object(web,'launch',return_value=dict(status='requested'))):
            p.start()
            self.addCleanup(p.stop)

    def run_cli(self,*args):
        return request(['assistant','chrome',*args])

    def test_safe_visit(self):
        for bad in ['http://example.org','file:///demo','https://127.0.0.1/',
                    'https://x.invalid/delete','https://x.invalid/?token=private',
                    'https://user:pwd@example.org','https://example.org/login',
                    'https://example.org/?signature=secret']:
            self.assertEqual(self.run_cli('visit','--url',bad)['status'],'blocked')
        web.launch.assert_not_called()
        self.run_cli('visit','--url',self.url)
        web.launch.assert_called_once_with(self.url)

    def test_search(self):
        self.run_cli('search','--query','a & b')
        web.launch.assert_called_once_with('https://www.bing.com/search?q=a+%26+b')

    def test_redirect(self):
        for url in [self.url,'https://example.org/checkout']:
            coded=base64.urlsafe_b64encode(url.encode()).decode().rstrip('=')
            link='https://www.bing.com/ck/a?u=a1'+coded
            self.assertEqual(web.destination(link),self.url if url==self.url else None)

    def test_match(self):
        a=Mock()
        a.window_text.return_value='Docs'
        a.iface_value.CurrentValue=self.url
        self.doc.descendants.return_value=[a]
        def follow(url):
            return self.run_cli('follow','--name','Docs','--window','1','--host','example.org',
                                '--url',url,'--confirm','OPEN')['status']
        self.assertEqual(follow('https://example.org/other'),'blocked')
        b=Mock()
        b.window_text.return_value='Docs'
        b.iface_value.CurrentValue='https://example.org/other'
        self.doc.descendants.return_value=[a,b]
        self.assertEqual(follow(self.url),'blocked')
        web.launch.assert_not_called()
        self.doc.descendants.return_value=[a]
        self.assertEqual(follow(self.url),'requested')

    def test_redact(self):
        a=Mock()
        a.element_info.control_type='Edit'
        a.element_info.element.CurrentIsPassword=True
        self.assertIsNone(web.field_key(a))
        a.window_text.assert_not_called()
        a.element_info.element.CurrentIsPassword=False
        a.element_info.element.CurrentIsEnabled=True
        a.element_info.automation_id=''
        a.window_text.return_value='existing value'
        a.iface_value.CurrentIsReadOnly=False
        a.iface_value.CurrentValue='existing value'
        self.assertFalse(web.field_key(a))

    def test_read_permission(self):
        for leaf in ('links','controls'):
            self.assertEqual(self.run_cli(leaf,'--host','example.org','--window','4','--confirm','no')['status'],'blocked')
        self.doc.descendants.assert_not_called()

    def test_find(self):
        self.doc.iface_text.DocumentRange.GetText.return_value='hello world'
        self.doc.descendants.return_value=[]
        self.assertFalse(web.locate(self.doc,'world')['in_view'])
        self.assertEqual(web.locate(self.doc,'missing')['status'],'not_found')

    @patch('xy_chrome_web.time.sleep')
    def test_minimized_and_nonempty(self,_):
        el=Mock()
        el.element_info.automation_id='a'
        el.element_info.element.CurrentIsPassword=False
        el.element_info.control_type='Edit'
        el.window_text.return_value='input'
        el.iface_value.CurrentIsReadOnly=False
        el.iface_value.CurrentValue='keep'
        self.doc.descendants.return_value=[el]
        def fill():
            return self.run_cli('fill','--window','4','--url',self.url,'--field','#a',
                                '--confirm','APPLY','--value','new')
        self.win.is_minimized.return_value=True
        self.assertEqual(fill()['reason'],'restore_window_first')
        self.win.is_minimized.return_value=False
        self.assertEqual(fill()['reason'],'nonempty_field')
        el.iface_value.SetValue.assert_not_called()

    @patch('xy_chrome_web.time.sleep')
    def test_settled(self,_):
        self.assertFalse(web.settled(Mock(),Mock(side_effect=[True,False])))
