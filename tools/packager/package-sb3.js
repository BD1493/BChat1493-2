// Usage: node package-sb3.js <in.sb3> <out.html> <options.json>
// Packages a Scratch 3 project into ONE self-contained HTML file with the official TurboWarp packager (MPL-2.0). Options were already
// validated/whitelisted by the Flask side; we clamp them again here. Prints one JSON line.
const fs = require("fs");
const Packager = require("@turbowarp/packager");
const [, , inp, outp, optp] = process.argv;
const clamp = (v, a, b) => Math.max(a, Math.min(b, Number(v) || a));
const col = (c) => (/^#[0-9a-fA-F]{6}$/.test(c || "") ? c : null);
(async () => {
  const o = JSON.parse(fs.readFileSync(optp, "utf8"));
  const project = await Packager.loadProject(fs.readFileSync(inp), () => {});
  const p = new Packager.Packager();
  p.project = project;
  const op = p.options;
  if (o.title) op.app.windowTitle = String(o.title).slice(0, 60);
  if (o.turbo) op.turbo = true;
  if (o.fps) op.framerate = clamp(o.fps, 10, 60);
  if (o.stageWidth && o.stageHeight) { op.stageWidth = clamp(o.stageWidth, 120, 1920); op.stageHeight = clamp(o.stageHeight, 90, 1080); }
  if (col(o.accent)) op.appearance.accent = col(o.accent);
  if (col(o.background)) op.appearance.background = col(o.background);
  if (o.loadingText) op.loadingScreen.text = String(o.loadingText).slice(0, 60);
  if (o.cloudLocal) op.cloudVariables.mode = "local";
  if (o.pointerLock) op.chunks.pointerlock = true;
  if (o.fullscreenButton) op.controls.fullscreen.enabled = true;
  if (o.autoplay) op.autoplay = true;
  if (o.iconBase64) { const b = Buffer.from(o.iconBase64, "base64"); if (b.length && b.length < 400000) op.app.icon = new Packager.Image(o.iconMime === "image/jpeg" ? "image/jpeg" : "image/png", b); }
  const r = await p.package();
  fs.writeFileSync(outp, Buffer.from(r.data));
  console.log(JSON.stringify({ ok: true, size: r.data.length }));
})().catch((e) => { console.log(JSON.stringify({ ok: false, error: String(e && e.message || e).slice(0, 200) })); process.exit(2); });
