"""Synthetic, text-redacted office views for paired visual planning trials."""
import base64
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation


def preview(path):
    path = Path(path)
    image = Image.new('RGB', (1024, 640), '#edf1f7')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('arial.ttf', 18)
    def label(x, y, value):
        draw.text((x, y), value, font=font, fill='#172e47')

    label(22, 10, 'Document layout   /   '+path.suffix.upper()+'   /   Text hidden')
    if path.suffix.lower() == '.pptx':
        deck = Presentation(str(path))
        for i, slide in enumerate(list(deck.slides)[:4]):
            x, y = 20 + i%2*500, 48 + i//2*294
            label(x, y, f'Slide {i+1}')
            y += 25
            draw.rectangle((x,y,x+480,y+255), fill='white')
            for shape in slide.shapes:
                if None in (shape.left,shape.top,shape.width,shape.height):
                    continue
                x1 = x + int(480*shape.left/deck.slide_width)
                y1 = y + int(255*shape.top/deck.slide_height)
                w = int(480*shape.width/deck.slide_width)
                h = int(255*shape.height/deck.slide_height)
                if w < 1 or h < 1:
                    continue
                role = shape.placeholder_format.type.name if shape.is_placeholder else shape.shape_type.name
                draw.rectangle((x1,y1,x1+w,y1+h),outline='#6987ac',width=2)
                if w>115 and h>21:
                    label(x1+4,y1+1,role+('  *' if shape.has_text_frame and shape.text else ''))
    elif path.suffix.lower() == '.xlsx':
        with ZipFile(path) as z:
            sheet = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
        setup = sheet.find('{*}pageSetup')
        keys = ('orientation','scale','fitToWidth','fitToHeight')
        label(22, 46, 'Sheet 1   '+ '   '.join(k+'='+setup.get(k,'-') for k in keys) if setup is not None else 'Sheet 1')
        for i,row in enumerate(sheet.iterfind('.//{*}row')):
            if i >= 22:
                break
            for j,cell in enumerate(row.findall('{*}c')[:16]):
                x,y = 22+j*61,85+i*24
                draw.rectangle((x,y,x+60,y+23),fill='white' if not len(cell) else '#cedff0')
                label(x+4,y,cell.get('r','')[:6])
    else:
        raise ValueError('unsupported office format')
    out = BytesIO()
    image.save(out,format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode('ascii')
