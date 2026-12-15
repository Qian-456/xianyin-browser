"""Check registered notices in a source directory or a source ZIP, offline."""
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

EXPECTED = {
    'LICENSE': ['MIT License', 'Copyright (c) 2026 Qian-456 and XianYin contributors'],
    'Brah-LICENSE.txt': ['Copyright (c) 2026 KenKai', 'MIT License'],
    'ACKNOWLEDGMENTS.md': ['Brah-LICENSE.txt', 'CC BY 4.0', 'OpenCLI', 'CLI-Anything'],
    'README.md': ['ACKNOWLEDGMENTS.md', 'LICENSE'],
    'translation_template.html': ['Daniel Foreman-Mackey', '10.21105/joss.00024',
                                  'creativecommons.org/licenses/by/4.0/', '翻译并重新排版'],
    'THIRD_PARTY_NOTICES.md': ['Brah-LICENSE.txt', 'CC BY 4.0', 'PySide6'],
}
DIGESTS = {'LICENSE': '1357e40d88ef15a358436cbfee9412e1b6033b16f19541bcf4c2f7194c3e9b91', 'Brah-LICENSE.txt': '86a34cb8ca6cc8ed94fc3e33f43285fc75a13fc8104be0999ba0f7287d31dc1e'}


def check(read):
    errors = []
    for name, markers in EXPECTED.items():
        try:
            data = read(name).decode('utf-8-sig').replace('\r\n', '\n')
        except (KeyError, OSError, UnicodeError):
            errors.append(name + ' missing or unreadable')
            continue
        if name in DIGESTS and hashlib.sha256(data.strip().encode()).hexdigest() != DIGESTS[name]:
            errors.append(name + ' changed; review full text')
        for marker in markers:
            if marker not in data:
                errors.append(name + ' missing ' + marker)
    if errors:
        raise SystemExit('\n'.join(errors))
    print('OK: registered source notices only')


if __name__ == '__main__':
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    if path.is_dir():
        check(lambda name: (path / name).read_bytes())
    else:
        with ZipFile(path) as archive:
            roots = [n[:-len('README.md')] for n in archive.namelist()
                     if n == 'README.md' or (n.endswith('/README.md') and n.count('/') == 1)]
            if 'README.md' in archive.namelist():
                roots = ['']
            if len(roots) != 1 or len(set(archive.namelist())) != len(archive.namelist()):
                raise SystemExit('Ambiguous archive or missing README.md')
            check(lambda name: archive.read(roots[0] + name))
