import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';

const css = readFileSync('compiled.css', 'utf8');
const js = readFileSync('compiled.js', 'utf8');
// esbuild's inline-script handling escapes script terminators. Fail rather
// than silently producing malformed HTML if either output is unsafe to embed.
if (/<\/style/i.test(css) || /<\/script/i.test(js)) {
  throw new Error('Unsafe closing tag in compiled output; fix before embedding.');
}
const out = process.argv[2] ?? 'dist/index.html';
mkdirSync(out.replace(/\/[^/]*$/, ''), { recursive: true });
writeFileSync(out, `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#f4f3ee">
  <title>Koach prototype</title>
  <link rel="icon" href="data:,">
  <style>${css}</style>
</head>
<body>
  <div id="root"></div>
  <script>${js}</script>
</body>
</html>
`);
