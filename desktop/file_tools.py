"""On-demand tools for explicitly selected files. No accounts or network."""
from pathlib import Path
import re
import zipfile


def notes(path):
    path=Path(path)
    if path.suffix.lower() not in ('.md','.txt') or path.stat().st_size>2_000_000:
        raise ValueError("仅支持小于 2 MB 的 UTF-8 Markdown 或文本")
    lines=path.read_text(encoding='utf-8-sig').splitlines()
    titles=[]
    todos=[]
    done=0
    block=None
    for s in lines:
        line=s.strip()
        if line.startswith(('~~~',chr(96)*3)):
            if not block:
                block=line[:3]
            elif line.startswith(block):
                block=None
            continue
        if block:
            continue
        heading=re.fullmatch(r'#{1,6}\s+(.+)',line)
        if heading:
            titles.append(heading[1])
        task=re.fullmatch(r'[-+*]\s+\[([ xX])\]\s+(.+)',line)
        if task:
            if task[1]==' ':
                todos.append(task[2])
            else:
                done+=1
    return f'标题 {len(titles)} · 已完成 {done} · 待办 {len(todos)}\n'+\
        '\n'.join([*titles[:10],*('□ '+s for s in todos[:25])])


def inspect_zip(path,cancelled=lambda:False):
    path=Path(path)
    if path.stat().st_size>128*1024**2:
        raise ValueError("压缩包太大")
    with zipfile.ZipFile(path) as z:
        items=z.infolist()
        total=sum(i.file_size for i in items)
        if len(items)>500 or total>128*1024**2 or any(i.flag_bits&1 for i in items):
            raise ValueError("过大或加密，未检查")
        for entry in items:
            with z.open(entry) as stream:
                while stream.read(65536):
                    if cancelled():
                        raise InterruptedError
        return f'CRC 校验通过 · {len(items)} 项 · 原始 {total} 字节\n'+'\n'.join(i.filename for i in items[:25])


def pack(paths,dest,cancelled=lambda:False):
    src=[Path(p) for p in paths]
    dest=Path(dest)
    if dest.suffix.lower()!='.zip' or not src or len(src)>100:
        raise ValueError('请选择 1 到 100 个文件')
    if len({p.name.casefold() for p in src})!=len(src) or any(p.is_symlink() or not p.is_file() for p in src):
        raise ValueError('文件重名、链接或不存在')
    if sum(i.stat().st_size for i in src)>120*1024**2:
        raise ValueError('总大小超过 120 MB')
    from tempfile import SpooledTemporaryFile
    from shutil import copyfileobj
    with SpooledTemporaryFile(max_size=2**20) as tmp:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for item in src:
                if cancelled():
                    raise InterruptedError
                z.write(item,item.name)
        tmp.seek(0)
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:
                raise ValueError('压缩结果异常')
        if cancelled():
            raise InterruptedError
        tmp.seek(0)
        with dest.open('xb') as out:
            copyfileobj(tmp,out)
    return f'新建归档 {dest.name}\n'+inspect_zip(dest,cancelled)


def media(path):
    path=Path(path)
    if path.suffix.lower() in ('.png','.jpg','.jpeg','.gif','.webp'):
        from PIL import Image
        with Image.open(path) as im:
            summary=f'{im.format} · {im.width}×{im.height} · {im.mode} · {getattr(im,"n_frames",1)} 帧'
            im.verify()
            return summary
    if path.suffix.lower() not in ('.mp4','.mov','.avi','.mkv','.webm'):
        raise ValueError('请选择本地图片或视频')
    import cv2
    f=cv2.VideoCapture(str(path))
    try:
        fps=f.get(cv2.CAP_PROP_FPS)
        frames=int(f.get(cv2.CAP_PROP_FRAME_COUNT))
        if not f.isOpened() or not fps>0 or frames<1:
            raise ValueError('缺少视频信息')
        wh=f'{int(f.get(cv2.CAP_PROP_FRAME_WIDTH))}×{int(f.get(cv2.CAP_PROP_FRAME_HEIGHT))}'
        marks=sorted({0,frames//2,frames-1})
        for frame in marks:
            f.set(cv2.CAP_PROP_POS_FRAMES,frame)
            if not f.read()[0]:
                raise ValueError('抽帧失败')
        return f'{wh} · {fps:.2f} fps · {frames} 帧 · 估计 {frames/fps:.2f} 秒 · 抽检 {len(marks)} 帧'
    finally:
        f.release()
