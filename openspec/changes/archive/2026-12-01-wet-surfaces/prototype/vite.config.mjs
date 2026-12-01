import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
const here = fileURLToPath(new URL(".", import.meta.url));
// run: web/client/node_modules/.bin/vite --config openspec/changes/wet-surfaces/prototype/vite.config.mjs
// POST /__save?name=x.png with a data URL body: a canvas snapshot written to shots/
const save = {
  name: "save",
  configureServer(server) {
    server.middlewares.use("/__save", (req, res) => {
      let body = "";
      req.on("data", (c) => (body += c));
      req.on("end", () => {
        const name = new URL(req.url, "http://x").searchParams.get("name").replace(/[^\w.-]/g, "");
        mkdirSync(here + "shots", { recursive: true });
        writeFileSync(here + "shots/" + name, Buffer.from(body.split(",")[1], "base64"));
        res.end("ok");
      });
    });
  },
};
export default {
  root: here,
  plugins: [save],
  server: { port: 5199, strictPort: true, watch: { ignored: ["**/shots/**"] }, fs: { allow: [fileURLToPath(new URL("../../../..", import.meta.url))] } },
};
