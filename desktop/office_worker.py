"""Private worker for xy. One application, one disposable document per process."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager

PROG = {'microsoft': {'sheet':'Excel.Application','ppt':'PowerPoint.Application'},
        'wps': {'sheet':'ket.Application','ppt':'kwpp.Application'}}
ALIGN = {'left':1,'center':2,'right':3}


def show_copy(path):
    """Restore only the window carrying this job's unique temporary filename."""
    import win32gui as gui
    restored = set()
    def collect(hwnd, matches):
        if gui.IsWindowVisible(hwnd) and path.stem.casefold() in gui.GetWindowText(hwnd).casefold():
            matches.append(hwnd)
        return True
    for _ in range(50):
        matches = []
        gui.EnumWindows(collect, matches)
        if len(matches)==1:
            hwnd = matches[0]
            if not gui.IsIconic(hwnd):
                return True
            if hwnd not in restored:
                gui.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
                restored.add(hwnd)
        time.sleep(.1)
    return False


@contextmanager
def com_document(family, path, reading, backend, visible=False):
    import pythoncom
    from win32com.client import DispatchEx, Dispatch
    pythoncom.CoInitialize()
    app = doc = None
    try:
        connect = Dispatch if visible and backend=='wps' and family=='sheet' else DispatchEx
        app = connect(PROG[backend][family])
        if visible and backend=='wps':
            app.Visible = True
        if family == 'sheet':
            doc = app.Workbooks.Open(str(path), 0, reading)
        else:
            doc = app.Presentations.Open(str(path), -1 if reading else 0, 0, -1 if visible else 0)
        if Path(doc.FullName).resolve() != path:
            doc = None
            raise RuntimeError('unexpected document')
        if visible and family=='sheet':
            app.Visible = True
        if visible and backend=='wps':
            window = doc.Windows.Item(1)
            if family=='sheet':
                window.Visible = True
            window.Activate()
        yield doc, str(app.Version)
        if not reading:
            doc.Save()
    finally:
        try:
            if doc is not None:
                if family == 'ppt':
                    doc.Saved = True
                    doc.Close()
                else:
                    doc.Close(False)
        finally:
            doc = app = None
            pythoncom.CoUninitialize()


def prop(name, value):
    import uno
    pair = uno.createUnoStruct('com.sun.star.beans.PropertyValue')
    pair.Name, pair.Value = name, value
    return pair


@contextmanager
def uno_document(path, reading, visible=False):
    import uno
    token = 'xy' + uuid.uuid4().hex
    pipe = 'pipe,name=' + token + ';urp;'
    executable = Path(os.environ['XY_LO_PROGRAM'])/'soffice.com'
    process = subprocess.Popen([str(executable), '-env:UserInstallation='+(path.parent/'profile').as_uri(),
                                '--nologo' if visible else '--headless','--norestore','--nodefault','--nofirststartwizard',
                                '--accept='+pipe+'StarOffice.ComponentContext'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=subprocess.CREATE_NO_WINDOW)
    desktop = doc = None
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver',local)
        for _ in range(160):
            try:
                ctx = resolver.resolve('uno:'+pipe+'StarOffice.ComponentContext')
                break
            except Exception:
                if process.poll() is not None:
                    raise RuntimeError('LibreOffice exited')
                time.sleep(.1)
        else:
            raise TimeoutError('UNO not ready')
        def service(name):
            return ctx.ServiceManager.createInstanceWithContext('com.sun.star.'+name,ctx)
        desktop = service('frame.Desktop')
        provider = service('configuration.ConfigurationProvider')
        config = provider.createInstanceWithArguments('com.sun.star.configuration.ConfigurationAccess',
            (prop('nodepath','/org.openoffice.Setup/Product'),))
        version = str(config.getByName('ooSetupVersionAboutBox'))
        options = (prop('Hidden',not visible),prop('ReadOnly', reading),prop('MacroExecutionMode',0),
                   prop('UpdateDocMode',0))
        doc = desktop.loadComponentFromURL(path.as_uri(), '_blank', 0, options)
        if doc is None:
            raise RuntimeError('UNO open failed')
        yield doc, version
        if not reading:
            doc.store()
    finally:
        if doc is not None:
            doc.dispose()
        if desktop is not None:
            desktop.terminate()
        try:
            process.wait(6)
        except subprocess.TimeoutExpired:
            process.terminate()


def sheet_op(doc, op, p, uno):
    n = p['sheet']
    tab = doc.Sheets.getByIndex(n-1) if uno else doc.Worksheets.Item(n)
    if op == 'rename':
        tab.Name = p['name']
        return
    region = tab.getCellRangeByName(p['range']) if uno else tab.Range(p['range'])
    if op == 'read':
        if uno:
            return region.getDataArray()
        value = region.Value2
        return value if isinstance(value,tuple) else [[value]]
    if op == 'write':
        rows = tuple(tuple(row) for row in p['values'])
        if uno:
            region.setDataArray(rows)
        else:
            region.Value2 = rows if len(rows)*len(rows[0])>1 else rows[0][0]
    elif op == 'formula':
        cell = region.getCellByPosition(0,0) if uno else region
        cell.Formula = p['formula']
        if uno:
            doc.calculateAll()
        else:
            tab.Calculate()
    elif op == 'style':
        if uno:
            import uno as api
            region.CharWeight = 150.0 if p['bold'] else 100.0
            region.CharHeight = float(p['size'])
            region.HoriJustify = api.Enum('com.sun.star.table.CellHoriJustify',p['align'].upper())
        else:
            region.Font.Bold = p['bold']
            region.Font.Size = p['size']
            region.HorizontalAlignment = {'left':-4131,'center':-4108,'right':-4152}[p['align']]
    elif op == 'format':
        if uno:
            import uno as api
            locale = api.createUnoStruct('com.sun.star.lang.Locale')
            locale.Language,locale.Country = 'en','US'
            fmt = doc.NumberFormats.queryKey(p['format'],locale,True)
            if fmt == -1:
                fmt = doc.NumberFormats.addNew(p['format'],locale)
            region.NumberFormat = fmt
        else:
            region.NumberFormat = p['format']
    elif op == 'clear':
        if uno:
            region.clearContents(1+2+4+16)
        else:
            region.ClearContents()
    elif op == 'sort':
        if uno:
            import uno as api
            field = api.createUnoStruct('com.sun.star.util.SortField')
            field.Field = p['column']-1
            field.SortAscending = p['order']=='asc'
            descriptor = list(region.createSortDescriptor())
            for item in descriptor:
                if item.Name=='ContainsHeader':
                    item.Value = False
                if item.Name=='SortFields':
                    item.Value = api.Any('[]com.sun.star.util.SortField',(field,))
            region.sort(tuple(descriptor))
        else:
            region.Sort(region.Cells.Item(1,p['column']),1 if p['order']=='asc' else 2,Header=2)
    else:
        raise ValueError(op)


def objects(page,uno):
    return ([page.getByIndex(i) for i in range(page.Count)] if uno else
            [page.Shapes.Item(i+1) for i in range(page.Shapes.Count)])


def ppt_op(doc,op,p,uno):
    pages = doc.DrawPages if uno else doc.Slides
    if op=='add-slide':
        if uno:
            page = pages.insertNewByIndex(pages.Count)
            page.Layout = 20
            shape = doc.createInstance('com.sun.star.drawing.TextShape')
            page.add(shape)
            position, size = shape.Position, shape.Size
            position.X = position.Y = 1500
            size.Width, size.Height = 16000, 2500
            shape.Position, shape.Size = position, size
            shape.String = p['text']
        else:
            slide = pages.Add(pages.Count+1,12)
            slide.Shapes.AddTextbox(1,45,45,450,70).TextFrame.TextRange.Text = p['text']
        return
    page = pages.getByIndex(p['slide']-1) if uno else pages.Item(p['slide'])
    shapes = objects(page,uno)
    if op == 'read':
        rows = []
        for s in shapes:
            text = ''
            if uno and hasattr(s,'String'):
                text = s.String
            elif not uno and s.HasTextFrame:
                text = s.TextFrame.TextRange.Text
            rows.append(dict(name=s.Name,text=text))
        return rows
    if op == 'notes':
        if uno:
            targets = [s for s in objects(page.getNotesPage(),True)
                       if s.ShapeType == 'com.sun.star.presentation.NotesShape']
            note, = targets
            note.String = p['text']
        else:
            targets = [s for s in objects(page.NotesPage,False)
                       if s.Type==14 and s.PlaceholderFormat.Type==2]
            note, = targets
            note.TextFrame.TextRange.Text = p['text']
        return
    shape, = [s for s in shapes if s.Name==p['shape']]
    if op == 'table-cell':
        r,c = p['row'],p['column']
        if uno:
            shape.Model.getCellByPosition(c-1,r-1).String = p['text']
        else:
            shape.Table.Cell(r,c).Shape.TextFrame.TextRange.Text = p['text']
    elif op == 'move':
        if uno:
            pos = shape.Position
            pos.X,pos.Y = [round(p[k]*2540/72) for k in ('x','y')]
            shape.Position = pos
        else:
            shape.Left,shape.Top = p['x'],p['y']
    elif op == 'text':
        if uno:
            shape.String = p['text']
        else:
            shape.TextFrame.TextRange.Text = p['text']
    elif op == 'style':
        if uno:
            cursor = shape.createTextCursor()
            cursor.gotoEnd(True)
            cursor.CharWeight = 150.0 if p['bold'] else 100.0
            cursor.CharHeight = float(p['size'])
            cursor.ParaAdjust = {'left':0,'center':3,'right':1}[p['align']]
        else:
            text = shape.TextFrame.TextRange
            text.Font.Bold = -1 if p['bold'] else 0
            text.Font.Size = p['size']
            text.ParagraphFormat.Alignment = ALIGN[p['align']]
    else:
        raise ValueError(op)


def main():
    job = json.load(sys.stdin.buffer)
    path = Path(job['path'])
    backend, family, op = job['backend'],job['family'],job['op']
    reading, uno = op=='read',backend=='libreoffice'
    visible = job.get('visible', False)
    runner = uno_document(path,reading,visible) if uno else com_document(family,path,reading,backend,visible)
    start = time.perf_counter()
    with runner as (doc,version):
        shown = None
        if visible:
            shown = bool(doc.CurrentController.Frame.ContainerWindow.isVisible()) if uno else show_copy(path)
        display = {}
        if visible:
            try:
                if not __package__:
                    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
                from desktop.office_view import surface
                display = surface(path,backend,doc)
            except Exception:
                display = dict(maximized=False,foreground=False)
        opened = time.perf_counter()
        data = (sheet_op if family=='sheet' else ppt_op)(doc,op,job['options'],uno)
        applied = time.perf_counter()
    return dict(version=version, data=data, window_shown=shown, **display, open_ms=round(1000*(opened-start)),
                edit_ms=round(1000*(applied-opened)), save_close_ms=round(1000*(time.perf_counter()-applied)))


if __name__ == '__main__':
    try:
        print(json.dumps(main(),allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(error=type(exc).__name__, detail=str(exc)[:280])))
