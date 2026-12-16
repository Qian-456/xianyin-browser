"""Experimental action mapping for a single explicitly selected office file."""
from pathlib import Path
from xianyin_cli import execute, local

PROMPT = """Choose the correct available desktop tool to handle the user task on the single current document. Return JSON only. Operations: {"op":"convert","dst":"Desktop/name.pdf"} exports a PDF. {"op":"copy","dst":"Desktop/name.pptx"} saves an unchanged copy. {"op":"edit","slide":1,"target":"title","text":"..."} sets a title or content placeholder (target title or content), preserving style. Optional style_from is the one-based slide number of a title to match. For a table use {"op":"edit","slide":1,"target":"table_row","row":1,"values":["...","..."]}. All indices start at 1. Use {"op":"unsupported"} if the tools cannot do it. Use paths relative to the user home. Preserve the current filename stem when requested."""


def available(suffix):
    """Single input, single new copy. No auxiliary files or desktop actions."""
    from xy_catalog import COMMANDS
    prefixes = {'.xlsx':'office.sheet.xlsx.', '.pptx':'office.ppt.layout.',
                '.docx':'office.doc.docx.'}
    prefix = prefixes.get(suffix.lower())
    if not prefix:
        return {}
    return {key:spec.options[3:] for key,spec in COMMANDS.items()
            if key.startswith(prefix) and spec.mode=='local'
            and spec.options[:3]==('root','src','dst') and 'image' not in spec.options}


def action_catalog(suffix):
    from xy_catalog import describe
    return {key:dict(title=describe(key,False)['title'],
                     args={k:v for k,v in describe(key,False)['options'].items()
                           if k not in ('--root','--src','--dst')})
            for key in available(suffix)}


def dispatch(root, current, action):
    """Return new file path. Caller owns delivery to the evaluation workspace."""
    root = Path(root).resolve(strict=True)
    source = local(root, current)
    op = action['op']
    if op=='edit' and 'command' in action:
        from xy import request
        key = action['command']
        options = available(source.suffix).get(key)
        args = action.get('args')
        if options is None or not isinstance(args,dict) or set(action)!={'op','command','args'}:
            raise ValueError('invalid office action')
        allowed = {o.rstrip('?').replace('_','-') for o in options}
        dest = source.with_name(source.stem+'-edited'+source.suffix)
        argv = key.split('.')+['--root',str(root),'--src',current,'--dst',dest.relative_to(root).as_posix()]
        for k,v in args.items():
            flag = k.removeprefix('--').replace('_','-')
            if flag not in allowed or type(v) not in (str,int,float):
                raise ValueError('invalid office parameter')
            allowed.remove(flag)
            argv.append('--'+flag+'='+str(v))
        result = request(argv)
        if result['status']!='verified' or not dest.is_file():
            raise ValueError('office edit not verified')
        return dest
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
