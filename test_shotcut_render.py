"""Offline integration check with Shotcut's own melt executable and fresh sources."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import cv2
import numpy as np

from desktop.shotcut import fixture


def _melt():
    if os.environ.get('SHOTCUT_MELT'):
        return Path(os.environ['SHOTCUT_MELT'])
    for env in ('LOCALAPPDATA', 'PROGRAMFILES'):
        root = os.environ.get(env)
        if root:
            exe = Path(root) / ('Programs/Shotcut' if env == 'LOCALAPPDATA' else 'Shotcut') / 'melt.exe'
            if exe.is_file():
                return exe
    found = shutil.which("melt")
    return Path(found) if found else None


class ShotcutRender(unittest.TestCase):
    def test_frame_sequence(self):
        melt = _melt()
        if not melt:
            self.skipTest("Install Shotcut or set SHOTCUT_MELT to melt executable")
        with tempfile.TemporaryDirectory() as tmp:
            project = fixture(tmp)
            # Render in a fresh folder; never overwrite media. Force serial
            # playback with no frame drops; FFV1 avoids loss at edit boundaries.
            result = subprocess.run(
                [str(melt), project.name, "-consumer", "avformat:render.mkv", "vcodec=ffv1",
                 "an=1", "real_time=-1", "terminate_on_pause=1"],
                cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True, timeout=90,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.assertEqual(result.returncode, 0, result.stderr[-1200:])
            output = cv2.VideoCapture(str(project.parent / 'render.mkv'))
            try:
                self.assertTrue(output.isOpened(), result.stderr[-1200:])
                self.assertAlmostEqual(output.get(cv2.CAP_PROP_FPS), 25, places=2)
                self.assertEqual(output.get(cv2.CAP_PROP_FRAME_COUNT), 150)
                for name, first in [('C', 25), ('A', 0), ('B', 50)]:
                    source = cv2.VideoCapture(str(project.parent / f'{name}.avi'))
                    try:
                        def mask(im):
                            return np.packbits(np.min(im[145:215], axis=2) > 160)
                        templates = []
                        colors = []
                        for _ in range(100):
                            ok, expected = source.read()
                            self.assertTrue(ok)
                            templates.append(mask(expected))
                            colors.append(expected[10,10].astype(int))
                        bits = np.array([x.bit_count() for x in range(256)], dtype=np.uint8)
                        templates = np.array(templates)
                        for i in range(first, first + 50):
                            ok, actual = output.read()
                            self.assertTrue(ok, f'missing {name} frame {i}')
                            self.assertEqual(actual.shape, (360,640,3))
                            self.assertLess(abs(actual[10,10] - colors[i]).mean(), 10, f'color {name} {i}')
                            # Require a unique, exact frame number match among all
                            # 100 timecodes, tolerating YUV conversion at edges.
                            distances = bits[templates ^ mask(actual)].sum(axis=1)
                            self.assertEqual(np.flatnonzero(distances == distances.min()).tolist(), [i],
                                             f'timecode {name} {i}')
                    finally:
                        source.release()
                self.assertFalse(output.read()[0], 'extra output frames')
            finally:
                output.release()


if __name__ == "__main__":
    unittest.main()
