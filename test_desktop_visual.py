import ctypes
import io
from unittest import TestCase, main
from unittest.mock import patch, Mock

from PIL import Image, ImageDraw, ImageFont

from desktop import visual as v


def sample(lines, dark=False, font='consola.ttf'):
    image = Image.new('RGB', (640, 300), 'black' if dark else 'white')
    painter = ImageDraw.Draw(image)
    face = ImageFont.truetype(font, 16)
    for i, line in enumerate(lines):
        painter.text((4, 4+20*i), line, font=face, fill='white' if dark else 'black')
    return image


class PixelAdapter(TestCase):
    def test_ocr_and_preview(self):
        for lines, dark, font in [(['LONDON', 'BERLIN', 'PARIS'], False, 'consola.ttf'),
                                  (['NORTH', 'SOUTH', 'WEST'], True, 'segoeui.ttf')]:
            image = sample(lines, dark, font)
            with patch.object(v, '_editor', return_value=2), patch.object(v, '_crop', return_value=image):
                self.assertEqual(v.read_lines(1), lines)
            with patch.object(v, '_frame', return_value=image):
                self.assertEqual(Image.open(io.BytesIO(v.capture(1))).size, image.size)

    def test_spacious_edit_with_caret(self):
        # Synthetic equivalent of the observed 28 px line pitch / 17 px ink.
        image = Image.new('RGB', (820, 420), '#f9f9f9')
        draw = ImageDraw.Draw(image)
        face = ImageFont.truetype('segoeui.ttf', 24)
        lines = ['NORTH', 'SOUTH', 'WEST']
        for i, word in enumerate(lines):
            draw.text((15, 31+i*28), word, anchor='lt', font=face, fill='black')
        draw.line((96, 54, 96, 81), fill='black')
        self.assertEqual(v._recognize(image), lines)

    def test_blank_or_missing(self):
        for lines in ([], ['FIRST', '', 'LAST']):
            with self.assertRaises(RuntimeError):
                v._rows(sample(lines))

    def test_interrupt_before_write(self):
        for focus, valid in [([2, 2, 3], lambda: True), ([2, 2], Mock(side_effect=[True, False]))]:
            with patch.object(v, '_editor', side_effect=focus), patch.object(v, '_send') as send, \
                    patch.object(v, '_user', return_value=Mock(GetAsyncKeyState=lambda key: 0)):
                with self.assertRaises(RuntimeError):
                    v.replace_line(1, 1, 'SAFE', valid)
                self.assertEqual(send.call_count, 1)
                self.assertTrue(all(event.payload.keyboard.vk for event in send.call_args.args[0]))

    def test_user_modifier(self):
        with patch.object(v, '_editor', return_value=2), patch.object(v, '_send') as send, \
                patch.object(v, '_user', return_value=Mock(GetAsyncKeyState=lambda key: -32768)):
            with self.assertRaises(RuntimeError):
                v.replace_line(1, 1, 'SAFE', lambda: True)
            send.assert_not_called()

    def test_input_format(self):
        self.assertEqual(ctypes.sizeof(v._Input), 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
        with patch.object(v, '_editor', return_value=2), patch.object(v, '_send') as send, \
                patch.object(v, '_user', return_value=Mock(GetAsyncKeyState=lambda key: 0)):
            v.replace_line(1, 2, 'SAFE', lambda: True)
            keys = [ev.payload.keyboard for ev in send.call_args_list[0].args[0]]
            self.assertEqual([k.vk for k in keys if not k.flags & 2], [17, 36, 40, 40, 16, 35])
            self.assertEqual([e.payload.keyboard.scan for e in send.call_args.args[0][::2]], list(map(ord, 'SAFE')))


if __name__ == '__main__':
    main()
