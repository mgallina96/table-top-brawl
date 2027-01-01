#!/bin/sh
# Builds the prototype page, .scratch/drops/page.html, from the working tree's sources: sh openspec/changes/falls-between-levels/prototype/build.sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../../.." && pwd)
out="$root/.scratch/drops"
mkdir -p "$out"
sed "s|\"../../../../web/client|\"$root/web/client|" "$here/main.ts.txt" > "$out/main.ts"
cat > "$out/vite.config.mjs" <<'V'
export default { root: process.env.PROTO_OUT, logLevel: "error", build: { outDir: ".", emptyOutDir: false, minify: false, rollupOptions: { external: [], output: { inlineDynamicImports: true } }, lib: { entry: "main.ts", name: "proto", formats: ["iife"], fileName: () => "main.js" } } };
V
(cd "$root/web/client" && PROTO_OUT="$out" node_modules/.bin/vite build --config "$out/vite.config.mjs")
python3 - "$root" "$here" "$out" <<'P'
import json, sys
from pathlib import Path
root, here, out = map(Path, sys.argv[1:])
figures = {n: json.loads((root / f"tests/fixtures/data/portraits/{n}.json").read_text()) for n in ("jointed", "skirted", "backed")}
script = f"const PORTRAITS={json.dumps(figures)};\n" + (out / "main.js").read_text()
page = (here / "page.html.txt").read_text().replace("__SCRIPT__", script.replace("</script", "<\\/script"))
(out / "page.html").write_text(page)
P
echo "$out/page.html"
