"""Internal worker run by LibreOffice Python with an isolated profile."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

import uno
from com.sun.star.connection import NoConnectException
from com.sun.star.beans import PropertyValue


def run(desktop):
    folder = Path(sys.argv[1])
    a = json.load(sys.stdin)
    props = tuple(PropertyValue(k,0,v,0) for k,v in
                  [('Hidden',True),('MacroExecutionMode',0),('UpdateDocMode',0)])
    doc = desktop.loadComponentFromURL((folder/'source.xlsx').as_uri(),'_blank',0,props)
    try:
        sheets = doc.Sheets
        data = sheets.getByName(a['sheet']).getCellRangeByName(a['area'])
        sheets.insertNewByName(a['name'],sheets.Count)
        ws = sheets.getByName(a['name'])
        tables = ws.getDataPilotTables()
        desc = tables.createDataPilotDescriptor()
        desc.setSourceRange(data.RangeAddress)
        fields = desc.getDataPilotFields()
        enum = lambda key: uno.Enum('com.sun.star.sheet.DataPilotFieldOrientation',key)
        fields.getByName(a['group_by']).Orientation = enum('ROW')
        measure = fields.getByName(a['amount'])
        measure.Orientation = enum('DATA')
        measure.Function = uno.Enum('com.sun.star.sheet.GeneralFunction','SUM')
        tables.insertNewByName('XYReport',ws.getCellByPosition(0,0).CellAddress,desc)
        doc.storeAsURL((folder/'result.xlsx').as_uri(),
                       (PropertyValue('FilterName',0,'Calc MS Excel 2007 XML',0),))
    finally:
        doc.close(True)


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
                run(desktop)
            finally:
                if desktop is not None:
                    desktop.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == '__main__':
    main()
