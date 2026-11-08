import { writeFileSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
const here = fileURLToPath(new URL(".", import.meta.url));
// POST /__save?name=x.png with a data URL body: a snapshot written to shots/; POST /__save?name=x.json with text: as is
const save = {
  name: "save",
  configureServer(server) {
    server.middlewares.use("/__save", (req, res) => {
      let body = "";
      req.on("data", (c) => (body += c));
      req.on("end", () => {
        const name = new URL(req.url, "http://x").searchParams.get("name").replace(/[^\w.-]/g, "");
        mkdirSync(here + "shots", { recursive: true });
        writeFileSync(here + "shots/" + name, body.startsWith("data:") ? Buffer.from(body.split(",")[1], "base64") : body);
        res.end("ok");
      });
    });
  },
};
export default {
  root: here,
  cacheDir: here + ".vite",
  plugins: [save],
  server: { port: 5198, strictPort: true, fs: { allow: [fileURLToPath(new URL("../../../..", import.meta.url))] } },
};
