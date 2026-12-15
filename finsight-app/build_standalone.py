"""Build FinSight.html: the app with data.json inlined, so it opens from disk."""
import json, pathlib
here = pathlib.Path(__file__).parent
html = (here / 'index.html').read_text()
data = json.dumps(json.load(open(here / 'data.json')), separators=(',', ':')).replace('</', '<\\/')
old = "fetch('data.json').then(async r => {\n  const rd = r.body.getReader(), parts = []; let n = 0;\n  for (;;) { const {done, value} = await rd.read(); if (done) break; parts.push(value); n += value.length; $('#load').textContent = `Loading FinSight pilot data… ${Math.round(n / 1024)} KB`; }\n  D = JSON.parse(new TextDecoder().decode(await new Blob(parts).arrayBuffer()));"
assert html.count(old) == 1
new = "Promise.resolve().then(async () => {\n  D = JSON.parse(document.getElementById('fs-data').textContent);"
html = html.replace(old, new).replace('</body>', '<script type="application/json" id="fs-data">' + data + '</script>\n</body>', 1)
# data script must sit before the main script runs its promise; it is parsed before the microtask only if earlier in the document
html = html.replace('<script type="application/json" id="fs-data">' + data + '</script>\n</body>', '</body>')
i = html.index('<script>') if '<script>' in html else html.index('<script')
html = html[:i] + '<script>window.FS_OFFLINE = true;</script>\n<script type="application/json" id="fs-data">' + data + '</script>\n' + html[i:]
(here / 'FinSight.html').write_text(html)
print('FinSight.html', round(len(html) / 1024), 'KB')
