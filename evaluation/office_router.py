"""Experimental action mapping for a single explicitly selected office file."""
from pathlib import Path
from xianyin_cli import execute, local

PROMPT = """Choose the correct available desktop tool to handle the user task on the single current document. Return JSON only. Operations: {"op":"convert","dst":"Desktop/name.pdf"} exports a PDF. {"op":"copy","dst":"Desktop/name.pptx"} saves an unchanged copy. {"op":"edit","slide":1,"target":"title","text":"..."} sets a title or content placeholder (target title or content), preserving style. Optional style_from is the one-based slide number of a title to match. For a table use {"op":"edit","slide":1,"target":"table_row","row":1,"values":["...","..."]}. All indices start at 1. Use {"op":"unsupported"} if the tools cannot do it. Use paths relative to the user home. Preserve the current filename stem when requested."""


def dispatch(root, current, action):
    """Return new file path. Caller owns delivery to the evaluation workspace."""
    root = Path(root).resolve(strict=True)
    source = local(root, current)
    op = action['op']
    if op == 'edit':
        dest = source.with_name(source.stem + '-edited.pptx')
        command = dict(op='pptx_edit', src=current, dst=dest.relative_to(root).as_posix(),
                       edits=[action])
    elif op in ('copy', 'convert'):
        dest = local(root, action['dst'])
        if op == 'convert':
            if dest.suffix.lower() != '.pdf':
                raise ValueError('only PDF export')
            from desktop.direct import convert
            if not convert(source, dest):
                raise ValueError('export failed')
            return dest
        if source.suffix.lower() != dest.suffix.lower():
            raise ValueError('copy must preserve format')
        command = dict(op='copy', src=current, dst=action['dst'])
    else:
        raise ValueError('unsupported')
    result = execute(root, dict(actions=[command]))
    if result['completed'] != 1:
        raise ValueError(result['error'])
    return dest
