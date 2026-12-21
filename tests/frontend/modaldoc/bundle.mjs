// Bundles the bench with rollup (from the repo's node_modules), mapping React and Decky to the stubs.
import { rollup } from "rollup";
import { existsSync, statSync } from "node:fs";
import { resolve, dirname } from "node:path";
const map = { "react": "stubs/react.js", "react/jsx-runtime": "stubs/jsx-runtime.js", "@decky/ui": "stubs/decky-ui.js",
  "@decky/api": "stubs/decky-api.js", "react-icons/fa": "stubs/fa.js" };
const b = await rollup({ input: process.argv[2], onwarn: () => {}, plugins: [{ name: "res", resolveId(id, imp) {
  if (map[id]) return resolve(map[id]);
  if (id.startsWith(".") && imp) { const p = resolve(dirname(imp), id);
    for (const c of [p, p + ".js", p + "/index.js"]) if (existsSync(c) && statSync(c).isFile()) return c; }
  return null; } }] });
await b.write({ file: process.argv[3], format: "iife" });
