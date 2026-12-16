"""Standalone synthetic LibreOffice smoke test. Run with LibreOffice's python.exe."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

import uno
from com.sun.star.connection import NoConnectException
from com.sun.star.beans import PropertyValue
from com.sun.star.awt import Point, Size


def check(document, kind, create):
    if kind == 'scalc':
        sheet = document.Sheets.getByIndex(0)
        cell = sheet.getCellRangeByName('A3')
        if create:
            sheet.getCellRangeByName('A1:A2').setDataArray(((15,), (27,)))
            cell.Formula = '=SUM(A1:A2)'
            cell.CellBackColor = 0xFFCC00
        document.calculateAll()
        return (cell.Formula, cell.Value, cell.CellBackColor) == ('=SUM(A1:A2)', 42, 0xFFCC00)
    if kind == 'swriter':
        body = document.Text
        cursor = body.createTextCursor()
        if create:
            body.String = 'First\rSecond'
        cursor.gotoStart(False)
        cursor.gotoEndOfParagraph(True)
        if create:
            cursor.CharHeight = 18.0
            cursor.CharWeight = 150.0
        first = (cursor.String, cursor.CharHeight, cursor.CharWeight)
        cursor.gotoNextParagraph(False)
        cursor.gotoEndOfParagraph(True)
        return first == ('First', 18, 150) and cursor.String == 'Second' and cursor.CharWeight != 150
    page = document.DrawPages.getByIndex(0)
    if create:
        for name, x in [('left', 2000), ('right', 9000)]:
            shape = document.createInstance('com.sun.star.drawing.RectangleShape')
            page.add(shape)
            shape.Name = name
            shape.Size = Size(4000, 2000)
            shape.Position = Point(x, 3000)
            shape.String = 'Same'
        shape.Position = Point(10000, 3000)
    positions = {s.Name:s.Position.X for s in page if s.Name in ('left','right') and s.String == 'Same'}
    return positions == {'left':2000, 'right':10000}


def run(desktop, folder):
    hidden = PropertyValue('Hidden', 0, True, 0)
    for kind, ext in [('scalc','ods'), ('swriter','odt'), ('simpress','odp')]:
        url = (folder / ('sample.' + ext)).as_uri()
        for create in (True, False):
            source = 'private:factory/' + kind if create else url
            doc = desktop.loadComponentFromURL(source, '_blank', 0, (hidden,))
            try:
                if not check(doc, kind, create):
                    raise ValueError((kind, create))
                if create:
                    doc.storeAsURL(url, ())
            finally:
                doc.close(True)
        print(ext, 'reopened OK', flush=True)


def main():
    ctx = uno.getComponentContext()
    resolver = ctx.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver', ctx)
    pipe = 'pipe,name=xy' + uuid.uuid4().hex + ';urp;'
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        with subprocess.Popen([str(Path(sys.executable).with_name('soffice.com')),
                               '-env:UserInstallation=' + (root/'profile').as_uri(),
                               '--headless', '--norestore', '--nofirststartwizard',
                               '--accept=' + pipe + 'StarOffice.ComponentContext'],
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            desktop = None
            try:
                for _ in range(100):
                    try:
                        remote = resolver.resolve('uno:' + pipe + 'StarOffice.ComponentContext')
                        break
                    except NoConnectException:
                        if proc.poll() is not None:
                            raise
                        time.sleep(.1)
                else:
                    raise TimeoutError('LibreOffice pipe')
                desktop = remote.ServiceManager.createInstanceWithContext('com.sun.star.frame.Desktop', remote)
                run(desktop, root)
            finally:
                if desktop is not None:
                    desktop.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == '__main__':
    main()
