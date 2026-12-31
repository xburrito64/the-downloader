import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { build, defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

/** The page that goes into a present (presents.py) is built along with the app, into one file that needs nothing else. */
const present = () => ({
  name: "present",
  apply: "build",
  async closeBundle() {
    const { output } = await build({
      configFile: false, logLevel: "warn", plugins: [svelte()],
      build: { target: "es2022", write: false, assetsInlineLimit: Infinity, cssCodeSplit: false, modulePreload: false,
        rollupOptions: { input: "src/present/main.js", output: { codeSplitting: false } } },
    });
    const code = output.filter((file) => file.type === "chunk").map((file) => file.code).join("\n").replaceAll("</script", "<\\/script");
    const style = output.filter((file) => file.fileName.endsWith(".css")).map((file) => file.source).join("\n");
    // Nothing may be fetched from anywhere: the page talks to nobody.
    const rules = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; media-src 'self' file:; base-uri 'none'; form-action 'none'";
    const page = readFileSync("present.html", "utf8")
      .replace("<title>", () => `<meta http-equiv="Content-Security-Policy" content="${rules}">\n    <title>`)
      .replace("</head>", () => `<style>${style}</style>\n  </head>`)
      .replace(/<script type="module" src=.*?<\/script>/, () => `<script type="module">${code}</script>`);
    mkdirSync("dist", { recursive: true });
    writeFileSync("dist/present.html", page);
  },
});

// The UI is built once into ui/dist. The engine serves those files; Node is not needed to run the app.
export default defineConfig({
  plugins: [svelte(), present()],
  build: { target: "esnext", assetsInlineLimit: 0 },
});
