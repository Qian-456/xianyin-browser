"""Offscreen. Mock only model answers and user confirmation, use a real local copy."""
import os
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook, load_workbook


class DesktopPlanTest(unittest.TestCase):
    def test_feedback_and_verified_copy(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QDialog,QMessageBox,QWidget
        from xy_finder import Finder
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.gen,parent.web = 1,object()
        w = Finder(parent)
        calls = []

        def mock_model(*args,**kwargs):
            calls.append((args[4],args[5]))

        def propose(sheet):
            w.plan_command()
            context,callback = calls.pop()
            callback(dict(command='office.sheet.xlsx.freeze',args=dict(sheet=sheet,dst='result.xlsx')))
            self.assertEqual(w.prefill[2]['--sheet'],sheet)
            return context

        def execute():
            w.execute_selected()
            limit = time.monotonic()+5
            while w.running and time.monotonic()<limit:
                app.processEvents()
                time.sleep(.01)
            self.assertFalse(w.running)

        with tempfile.TemporaryDirectory() as d, \
             patch('planning_model.api_key',return_value='test'), \
             patch('planning_model.decide',side_effect=mock_model), \
             patch.object(QDialog,'exec',return_value=QDialog.Accepted), \
             patch.object(QMessageBox,'exec',return_value=QMessageBox.Yes):
            src = Path(d)/'source.xlsx'
            product = Path(d)/'result.xlsx'
            book = Workbook()
            book.active.title = 'Actual'
            book.active.append(['a','b'])
            book.save(src)
            before = src.read_bytes()
            w.show()
            w.document = src
            w.query.setText('冻结首行')
            w.plan_command()
            w.query.setText('取消')
            calls.pop()[1](dict(command='office.sheet.xlsx.freeze',args={}))
            self.assertIsNone(w.prefill)
            w.query.setText('冻结首行')
            context = propose('Wrong')
            self.assertEqual(context['structure']['sheets'][0]['sheet'],'Actual')
            self.assertNotIn(str(src),str(context))
            execute()
            self.assertFalse(product.exists())
            self.assertIsNotNone(w.repair)
            context = propose('Actual')
            self.assertTrue(context['feedback'])
            execute()
            self.assertEqual(load_workbook(product).active.freeze_panes,'A2')
            self.assertEqual(before,src.read_bytes())
            w.worker.pool.shutdown()
            w.hide()
