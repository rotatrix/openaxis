"""Root-level help.md; H1 headings become ordered UI sections."""
import re
from pathlib import Path

MAX_BYTES = 256 * 1024


def parse(markdown):
    sections, lines, fence, directives = [], [], None, []
    def finish():
        if sections:
            sections[-1]['markdown'] = ''.join(lines).strip()
        elif ''.join(lines).strip():
            raise ValueError('Help must start with an H1 heading')
        lines.clear()
    for line in markdown.splitlines(keepends=True):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line.rstrip())
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            lines.append(line)
            continue
        if marker:
            fence = marker[1]
            lines.append(line)
            continue
        # Container directives may contain headings. Only headings outside them
        # define app help sections; preserve the block for the Markdown renderer.
        directive = re.match(r'^ {0,3}(:{3,})(.*)$', line.rstrip())
        if directive:
            tail = directive[2].strip()
            if not tail and directives and len(directive[1]) >= directives[-1]:
                directives.pop()
            elif re.match(r'^[A-Za-z][\w-]*(?:\[|\{|$)', tail):
                directives.append(len(directive[1]))
            lines.append(line)
            continue
        if directives:
            lines.append(line)
            continue
        heading = re.match(r'^ {0,3}# +(.+?) *$', line.rstrip())
        if heading:
            finish()
            title = re.sub(r' +#+ *$', '', heading[1]).strip()
            key = re.sub(r'[^\w]+', '-', title.lower()).strip('-')
            if not key or key in {section['id'] for section in sections}:
                raise ValueError('Help headings must produce unique nonempty section IDs')
            sections.append(dict(id=key, title=title, markdown=''))
        else:
            lines.append(line)
    finish()
    return {'sections': sections}


def read(root):
    root = Path(root).resolve()
    path = root / 'help.md'
    if not path.exists():
        return {'sections': []}
    if not path.resolve().is_relative_to(root) or path.stat().st_size > MAX_BYTES:
        raise ValueError('Help Markdown must be inside the package and at most 256 KiB')
    return parse(path.read_text(encoding='utf-8'))
