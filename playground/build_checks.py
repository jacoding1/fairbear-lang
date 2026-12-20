"""Run in the playground directory with the pinned runtime cached."""
import build

for url in ('file:///unused', 'http://registry.npmjs.org/x', 'https://example.invalid/x',
            'https://registry.npmjs.org@example.invalid/x', 'https://raw.githubusercontent.com:80/x'):
    try:
        build.download(url)
    except ValueError:
        continue
    raise AssertionError('Unexpected URL accepted: ' + url)
print('PASS: build download allowlist')
