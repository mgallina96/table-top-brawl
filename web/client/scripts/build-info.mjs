// After `vite build`: static/build.json records the hash of web/client/src/, so a test can tell a stale bundle.
// The hash: sha256 over every file under src/ in sorted POSIX path order, each as "<path>\n<content>\n" with CRLF read
// as LF (a Windows checkout and a Linux one hash alike). tests/test_web_replay.py computes the same.
import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL("..", import.meta.url));
const src = join(here, "src");
const out = join(here, "..", "..", "src", "fights", "web", "static", "build.json");

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

const paths = files(src)
  .map((p) => relative(src, p).split(sep).join("/"))
  .sort();
const hash = createHash("sha256");
for (const p of paths) {
  const text = readFileSync(join(src, p), "utf8").replaceAll("\r\n", "\n");
  hash.update(`${p}\n${text}\n`, "utf8");
}
writeFileSync(out, JSON.stringify({ sources: hash.digest("hex"), files: paths.length }, null, 2) + "\n");
console.log(out);
