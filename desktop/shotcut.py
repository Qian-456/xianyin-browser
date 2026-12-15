"""Create new editable single-track Shotcut projects, inspect timelines offline.

Only local constant-rate sources matching the project profile are supported.
The caller selects the destination. Neither clips nor old projects are replaced.
"""
from fractions import Fraction
from pathlib import Path
import xml.etree.ElementTree as ET


def _prop(node, key, value):
    ET.SubElement(node, "property", name=key).text = str(value)


def _number(seconds, fps):
    frame = Fraction(str(seconds)) * fps
    if frame.denominator != 1:
        raise ValueError("cut is not on a frame boundary")
    return int(frame)


def _probe(path):
    import cv2
    video = cv2.VideoCapture(str(path))
    try:
        if not video.isOpened():
            raise ValueError("video unavailable")
        return (video.get(cv2.CAP_PROP_FPS), int(video.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(video.get(cv2.CAP_PROP_FRAME_HEIGHT)), int(video.get(cv2.CAP_PROP_FRAME_COUNT)))
    finally:
        video.release()


def build_project(path, clips, fps=25) -> Path:
    """Build .mlt from (path, first second, exclusive end second) triples."""
    path = Path(path).resolve()
    if path.suffix.lower() != ".mlt" or type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("expected .mlt and integral frame rate")
    specs = []
    shape = None
    for source, start, end in clips:
        source = Path(source).resolve(strict=True)
        if not source.is_file() or source.suffix.lower() not in {'.mp4', '.avi', '.mov', '.mkv', '.webm'}:
            raise ValueError("unsupported source")
        rate, width, height, frames = _probe(source)
        first, stop = _number(start, fps), _number(end, fps)
        if not 0 <= first < stop <= frames or abs(rate - fps) > 0.001:
            raise ValueError("range or frame rate mismatch")
        if min(width, height) <= 0 or shape not in (None, (width, height)):
            raise ValueError("incompatible dimensions")
        shape = width, height
        specs.append((source, first, stop, frames))
    if not specs:
        raise ValueError("empty timeline")
    total = sum(stop - first for _, first, stop, _ in specs)
    root = ET.Element("mlt", LC_NUMERIC="C", producer="main_bin", title="Shotcut")
    aspect = Fraction(*shape)
    ET.SubElement(root, "profile", width=str(width), height=str(height), progressive="1",
                  frame_rate_num=str(fps), frame_rate_den="1", sample_aspect_num="1",
                  sample_aspect_den="1", display_aspect_num=str(aspect.numerator),
                  display_aspect_den=str(aspect.denominator), colorspace="709")
    for i, (source, first, stop, frames) in enumerate(specs):
        clip = ET.SubElement(root, "chain", id=f"chain{i}", out=str(frames - 1))
        _prop(clip, "length", frames)
        _prop(clip, "resource", source.as_posix())
        _prop(clip, "mlt_service", "avformat")
        _prop(clip, "shotcut:caption", source.name)
    media = ET.SubElement(root, "playlist", id="main_bin")
    _prop(media, "xml_retain", 1)
    for i, (_, _, _, frames) in enumerate(specs):
        ET.SubElement(media, "entry", producer=f"chain{i}", out=str(frames - 1))
    black = ET.SubElement(root, "producer", id="black", out=str(total - 1))
    _prop(black, "length", total)
    _prop(black, "resource", 0)
    _prop(black, "mlt_service", "color")
    background = ET.SubElement(root, "playlist", id="background")
    ET.SubElement(background, "entry", producer="black", out=str(total - 1))
    track = ET.SubElement(root, "playlist", id="playlist0")
    _prop(track, "shotcut:video", 1)
    _prop(track, "shotcut:name", "V1")
    for i, (_, first, stop, _) in enumerate(specs):
        # MLT's out point is inclusive.
        ET.SubElement(track, "entry", {"producer": f"chain{i}", "in": str(first), "out": str(stop - 1)})
    mixer = ET.SubElement(root, "tractor", id="tractor0", out=str(total - 1))
    _prop(mixer, "shotcut", 1)
    _prop(mixer, "shotcut:projectAudioChannels", 2)
    ET.SubElement(mixer, "track", producer="background")
    ET.SubElement(mixer, "track", producer="playlist0")
    for i, service in enumerate(("mix", "frei0r.cairoblend")):
        transition = ET.SubElement(mixer, "transition", id=f"transition{i}")
        for key, value in (("a_track", 0), ("b_track", 1), ("mlt_service", service), ("always_active", 1)):
            _prop(transition, key, value)
        _prop(transition, "sum" if i == 0 else "disable", 1)
    ET.indent(root)
    with path.open("xb") as stream:
        ET.ElementTree(root).write(stream, encoding="utf-8", xml_declaration=True)
    return path


def inspect_timeline(path) -> list[dict]:
    """Read .mlt metadata without opening or executing any referenced resources."""
    root = ET.parse(path).getroot()
    profile = root.find("profile")
    rate = Fraction(int(profile.attrib["frame_rate_num"]), int(profile.attrib["frame_rate_den"]))
    def frame(value):
        if ":" not in value:
            return int(value)
        h, m, s = value.split(":")
        return round((int(h) * 3600 + int(m) * 60 + Fraction(s)) * rate)

    objects = {n.attrib["id"]: n for n in root if "id" in n.attrib}
    tracks = root.findall("tractor")[-1].findall("track")
    if len(tracks) != 2:
        raise ValueError("expected background and one track")
    track = objects[tracks[-1].attrib["producer"]]
    if track.tag != "playlist" or track.find("blank") is not None:
        raise ValueError("expected contiguous video track")
    result = []
    for entry in track.findall("entry"):
        clip = objects[entry.attrib["producer"]]
        source = clip.findtext("property[@name='resource']")
        start, end = frame(entry.get("in", "0")), frame(entry.attrib["out"]) + 1
        if not source or not 0 <= start < end:
            raise ValueError("invalid clip")
        result.append(dict(source=source, start_frame=start, end_frame=end))
    return result


def fixture(folder) -> Path:
    """Synthetic 3 x 4s frame-coded BGR videos → editable 6s C/A/B timeline."""
    import cv2
    import numpy as np
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for label, color in zip('ABC', [(30,30,200), (30,180,30), (200,30,30)]):
        path = folder / (label + ".avi")
        with path.open("xb"):
            pass
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 25, (640, 360))
        try:
            if not writer.isOpened():
                raise RuntimeError("MJPEG encoder unavailable")
            for f in range(100):
                img = np.full((360,640,3), color, dtype=np.uint8)
                cv2.putText(img, f"{label}   00:00:{f//25:02d}:{f%25:02d}", (40,195),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.6, (255,255,255), 3)
                writer.write(img)
        finally:
            writer.release()
        files.append(path)
    a,b,c = files
    return build_project(folder / "timeline.mlt", [(c,1,3), (a,0,2), (b,2,4)])
