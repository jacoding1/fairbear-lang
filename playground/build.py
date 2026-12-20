"""Build an offline page without executing the interpreter or npm scripts."""
import base64, hashlib, html, json, tarfile
from http.client import HTTPSConnection
from urllib.parse import urlsplit
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent

def download(url):
    target = urlsplit(url)
    if target.scheme != 'https' or target.netloc not in ('registry.npmjs.org', 'raw.githubusercontent.com'):
        raise ValueError('Unexpected download origin')
    client = HTTPSConnection(target.netloc, timeout=60)
    try:
        client.request('GET', target.path)
        response = client.getresponse()
        if response.status != 200:  # refuse redirects as well
            raise ValueError(f'Download returned HTTP {response.status}')
        limit = 8 * 1024 * 1024
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError('Download too large')
        return data
    finally:
        client.close()


def asset(name, url, digest):
    path = here / name
    data = path.read_bytes() if path.exists() else download(url)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Unexpected checksum: ' + name)
    if not path.exists():
        path.write_bytes(data)
    return path

archive = asset('runtime.tgz', 'https://registry.npmjs.org/pyodide/-/pyodide-0.27.7.tgz',
                '89d5d952675eb08e11286e52c7238f1248ce71726e896db9703e73bef23dc343')
licenses = [root / 'LICENSE', asset('pyodide.license', 'https://raw.githubusercontent.com/pyodide/pyodide/0.27.7/LICENSE',
            '1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5'),
            asset('python.license', 'https://raw.githubusercontent.com/python/cpython/v3.12.7/LICENSE',
            '3b2f81fe21d181c499c59a256c8e1968455d6689d269aa85373bfb6af41da3bf')]

def read(path):
    return path.read_text(encoding='utf8')

with tarfile.open(archive) as tar:
    def get(name):
        stream = tar.extractfile('package/' + name)
        if stream is None:
            raise ValueError(name)
        return stream.read()
    assets = {n: base64.b64encode(get(n)).decode() for n in ['pyodide.asm.wasm','python_stdlib.zip','pyodide-lock.json']}
    modules = '__init__ checker diagnostics graphics interpreter lexer nodes parser steps types'.split()
    files = {n+'.py': read(root / 'fairbear' / (n+'.py')) for n in modules}
    from cooperative import adapt
    files['interpreter.py'] = adapt(files['interpreter.py'])
    worker = '\n'.join([get('pyodide.js').decode(), get('pyodide.asm.js').decode(),
        'const assets='+json.dumps(assets)+', files='+json.dumps(files)+', bridge='+json.dumps(read(here/'bridge.py'))+';',read(here/'worker.js')])
page = read(here/'page.html').replace('LIVE_CONTROLS',read(here/'controls.js')).replace('LEARNING_TOOLS',read(here/'learning.js')).replace('LICENSE_TEXT',html.escape('\n\n'.join(map(read,licenses))))
for token, name in [('TABLE','04_times_tables'),('SHOP','15_shopping_list'),
                    ('PIANO','14_piano'),('PAINT','13_paint'),('STARS','12_catch_the_stars')]:
    page = page.replace(token+'_SOURCE',json.dumps(read(root/'examples'/(name+'.farrin'))).replace('<',r'\u003c'))
script = page.split('<script>')[1].split('</script>')[0]
digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
page = page.replace('SCRIPT_DIGEST', digest)
out = here/'index.html'
out.write_text(page.replace('WORKER_SOURCE',worker.replace('<'+'/script',r'<\/script')),encoding='utf8')
print(out, out.stat().st_size, 'bytes')