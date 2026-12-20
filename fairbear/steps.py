"""Bounded, plain-text previews shared by CLI and browser stepping."""
from itertools import islice
import sys
from .diagnostics import split_loc
from .interpreter import FbList, FbDict, FbRecord, FbVariant, fmt


def clean(text, limit=160):
    return ''.join(c if c.isprintable() else '?' for c in text[:limit]) + ('...' if len(text) > limit else '')


def preview(value, depth=0):
    if isinstance(value, str):
        return fmt(value[:80], True) + ('...' if len(value) > 80 else '')
    if isinstance(value, (FbRecord, FbVariant)):
        return clean(value.type.name) + '(...)'
    if isinstance(value, (FbList, FbDict)):
        if depth >= 2:
            return '...'
        items = value.items
        if isinstance(value, FbList):
            left, right = '[', ']'
            parts = [preview(v, depth+1) for v in items[:4]]
        else:
            left, right = '{', '}'
            parts = [preview(k, depth+1) + ': ' + preview(v, depth+1) for k,v in islice(items.items(),4)]
        if len(items) > 4:
            parts.append('...')
        return left + ', '.join(parts) + right
    return fmt(value, True)


def variables(frame):
    rows = [clean(name, 40) + ' = ' + clean(preview(value)) for name,value in islice(frame.items(), 20)]
    if len(frame) > 20:
        rows.append('...')
    return '\n'.join(rows)


def terminal_steps(files):
    lines = [(clean(name), text.replace('\r\n', '\n').replace('\r', '\n').split('\n')) for name,text in files]
    interactive = sys.stdin.isatty() and sys.stderr.isatty()
    tracing = True

    def step(statement, frame):
        nonlocal tracing
        if not tracing:
            return
        idx, line = split_loc(statement.line)
        name, source = lines[idx]
        print(f'{name}:{line}  {clean(source[line-1].strip())}', file=sys.stderr)
        if frame:
            print(variables(frame), file=sys.stderr)
        if interactive:
            print('[Enter] Step   [c] Continue   [q] Stop ', file=sys.stderr, end='', flush=True)
            choice = sys.stdin.readline()
            if not choice or choice.strip().lower() == 'q':
                raise KeyboardInterrupt
            tracing = choice.strip().lower() != 'c'
    return step
