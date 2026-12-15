import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

import cv2

from desktop.shotcut import fixture, inspect_timeline, build_project


class Shotcut(unittest.TestCase):
    def test_project(self):
        with tempfile.TemporaryDirectory() as folder:
            path = fixture(Path(folder) / '素材 & cuts')
            timeline = inspect_timeline(path)
            self.assertEqual([(Path(c['source']).name, c['start_frame'], c['end_frame'])
                              for c in timeline], [('C.avi', 25, 75), ('A.avi', 0, 50), ('B.avi', 50, 100)])
            document = ET.parse(path)
            track = document.find("./playlist[@id='playlist0']")
            self.assertEqual([int(e.get('out')) for e in track.findall('entry')], [74,49,99])
            self.assertEqual(document.find("./tractor").get("out"), "149")
            for clip, color in zip(timeline, [0,2,1]):
                video = cv2.VideoCapture(clip['source'])
                try:
                    for frame in [clip['start_frame'], clip['end_frame'] - 1]:
                        video.set(cv2.CAP_PROP_POS_FRAMES, frame)
                        ok, image = video.read()
                        self.assertTrue(ok)
                        self.assertEqual(image[10,10,:].argmax(), color)
                finally:
                    video.release()
            before = path.read_bytes()
            clip = timeline[0]['source']
            with self.assertRaises(FileExistsError):
                build_project(path, [(clip, 0, 1)])
            self.assertEqual(before, path.read_bytes())
            for start, end in [(0,5),(1,1),(-1,1),(0.01,1)]:
                with self.assertRaises(ValueError):
                    build_project(path.parent / 'invalid.mlt', [(clip, start, end)])
            self.assertFalse((path.parent / 'invalid.mlt').exists())
            # Clock-valued MLT cuts are common when saved by Shotcut.
            track.find("entry").set("out", "00:00:02.960")
            copy = path.parent / "clock.mlt"
            document.write(copy, encoding="utf-8")
            self.assertEqual(inspect_timeline(copy), timeline)


if __name__ == "__main__":
    unittest.main()
