"""Synthetic BU forms only. A preflight result guarantees no submit click."""
import base64
import re
from weakref import WeakSet

BASE = 'https://browser-use.github.io/stress-tests/challenges/'
ATTEMPTED = WeakSet()
CAPTCHA = re.compile(r'captcha|人机验证|验证码', re.I)
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
INFO = r"""e=>{
 const kind=e.isContentEditable?'editable':e.getAttribute('role')==='combobox'&&e.tagName==='INPUT'?'combobox':e.type;
 const label=e.labels?.[0]?.innerText||e.getAttribute('aria-label')||e.placeholder||e.closest('label')?.innerText||'';
 const required=e.required||e.getAttribute('aria-required')==='true'||label.includes('*');
 const choice=['radio','checkbox'].includes(kind);
 const value=e.type==='file'?(e.files?.length?'attached':''):e.isContentEditable?e.innerText:e.value;
 const options=Array.from(e.options||[],o=>o.text).slice(0,10).join('|');
 return {kind,value,checked:e.checked,required,invalid:!!e.willValidate&&!e.validity.valid,
 label:[kind,e.name||e.id,label,required?'required':'',choice?(e.checked?'checked':'unchecked'):'',
 value,e.accept,options,e.validationMessage].filter(Boolean).join(' ').replace(/\s+/g,' ').slice(0,210)}
}"""


def snapshot(page, form):
    if not form:
        raise ValueError('Only synthetic forms supported')
    if not page.url.startswith(BASE):
        return 'restricted', []
    texts, items = [], []
    for frame in page.frames:
        if not frame.url.startswith(BASE):
            continue
        try:
            body = frame.locator('body').inner_text(timeout=800)
            if CAPTCHA.search(frame.url + ' ' + body):
                return 'Manual verification required', []
            texts.append(body[:900])
            for el in frame.locator('input,select,textarea,[contenteditable=true]').all()[:32]:
                if el.is_disabled() or (not el.is_visible() and el.get_attribute('type') != 'file'):
                    continue
                info = el.evaluate(INFO)
                if info['kind'] not in ('submit','button','reset','hidden','password','image'):
                    items.append((el, info['label']))
        except Exception:
            return 'Incomplete form observation', []
    return '\n'.join(texts)[:1400]+'\nFields:\n'+'\n'.join(f'{i} {s}' for i,(_,s) in enumerate(items)), items


def fill_one(el, val, kind):
    if kind == 'file':
        image = 'image/' in (el.get_attribute('accept') or '').lower() or '.png' in (el.get_attribute('accept') or '').lower()
        el.set_input_files(dict(name='fixture.png' if image else 'fixture.txt',
                                mimeType='image/png' if image else 'text/plain',
                                buffer=PNG if image else b'synthetic test fixture'), timeout=900)
    elif kind in ('radio','checkbox'):
        if val.lower() not in ('no','false','0'):
            el.check(timeout=800)
        elif kind == 'checkbox':
            el.uncheck(timeout=800)
    elif kind.startswith('select'):
        opts = el.locator('option').evaluate_all('os=>os.map(o=>[o.text.trim(),o.value])')
        matches = [v for t,v in opts if val.casefold() in (t.casefold(),v.casefold())]
        if len(matches) != 1:
            raise ValueError('ambiguous selection')
        el.select_option(value=matches[0], timeout=800)
    else:
        el.fill(val, timeout=850)
        if kind == 'combobox':
            scope = el.locator('xpath=ancestor::html')
            scope.get_by_role('option', name=val, exact=True).click(timeout=1000)
        el.blur(timeout=600)


def apply_form(page, items, values):
    if not page.url.startswith(BASE) or page in ATTEMPTED:
        return 'restricted'
    if not items:
        return 'no usable fields or manual verification required'
    errors = []
    for i,(el,label) in enumerate(items):
        val = str(values.get(str(i),'')).strip()[:180]
        if not val:
            continue
        try:
            if not page.url.startswith(BASE) or not el.evaluate('e=>e.ownerDocument.URL.startsWith("' + BASE + '")'):
                return 'restricted'
            fill_one(el, val, label.split()[0])
        except Exception:
            errors.append(f'{i} fill failed')
    page.wait_for_timeout(160)
    for i,(el,label) in enumerate(items):
        try:
            data = el.evaluate(INFO, timeout=750)
            if data['invalid'] or (data['kind'] not in ('radio','checkbox') and
                                   (data['required'] or values.get(str(i))) and not str(data['value'] or '').strip()):
                errors.append(f'{i} missing/invalid')
        except Exception:
            errors.append(f'{i} stale')
    if errors:
        return 'preflight: ' + ', '.join(errors)[:240]
    for frame in page.frames:
        if not page.url.startswith(BASE) or not frame.url.startswith(BASE):
            continue
        buttons = frame.locator('button[type=submit],input[type=submit],form button:not([type])').filter(visible=True)
        if not buttons.count():
            continue
        if buttons.count() != 1:
            return 'ambiguous submit'
        if not buttons.first.is_enabled():
            return 'preflight: submit disabled'
        ATTEMPTED.add(page)
        try:
            buttons.first.click(timeout=1200)
            return 'clicked'
        except Exception:
            return 'uncertain'
    return 'no submit button'
