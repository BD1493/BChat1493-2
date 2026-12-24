"""BC DevLab: Scratch .sb3 -> one self-contained HTML file, using the official TurboWarp packager (Node, MPL-2.0) in tools/packager.
Free: default settings. 'Turbo & Widescreen' unlock: 60 FPS, turbo, custom stage size, loading screen colours/text, local cloud-variable simulation.
'Standalone exporter' unlock: window title, favicon, pointer-lock, fullscreen button, autoplay. Projects are processed in a temp folder and never stored."""
import base64, io, json, os, re, shutil, subprocess, tempfile, time, zipfile
from flask import Blueprint, request, jsonify, Response
from db import db
from modules.utils import login_required, current_user

sb3_bp = Blueprint("sb3", __name__)
TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "packager")
MAX_IN, MAX_UNZIPPED, MAX_FILES = 8 * 1024 * 1024, 60 * 1024 * 1024, 2000
_hits = {}


def available():
    if not shutil.which("node"): return False, "Node.js isn't installed on this server."
    if not os.path.isdir(os.path.join(TOOL, "node_modules", "@turbowarp", "packager")): return False, "The packager isn't installed yet (the owner needs to run `npm ci` in tools/packager)."
    return True, ""


def _rate(u, limit=8, window=3600):
    now = time.time(); h = [t for t in _hits.get(u, []) if now - t < window]
    if len(h) >= limit: _hits[u] = h; return False
    h.append(now); _hits[u] = h; return True


def check_sb3(data):
    """Return an error string, or None if the archive looks like a sane Scratch 3 project."""
    if len(data) > MAX_IN: return "Projects must be under 8 MB."
    if not data.startswith(b"PK\x03\x04"): return "That isn't a Scratch 3 project (.sb3) file."
    try:
        z = zipfile.ZipFile(io.BytesIO(data)); infos = z.infolist()
    except zipfile.BadZipFile: return "That file is damaged or isn't a real .sb3."
    if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_UNZIPPED: return "That project is too big to unpack safely."
    if any(i.filename.startswith(("/", "..")) or ".." in i.filename.split("/") for i in infos): return "That project contains unsafe file paths."
    if "project.json" not in [i.filename for i in infos]: return "No project.json inside — is this a Scratch 3 (.sb3) project? (Scratch 2 .sb2 files aren't supported.)"
    try:
        pj = json.loads(z.read("project.json"))
        if not isinstance(pj, dict) or "targets" not in pj: return "That project file isn't in Scratch 3 format."
    except Exception: return "The project.json inside couldn't be read."
    return None


def build_options(form, owned):
    """Whitelist + gate the options. Returns (options_dict, ignored_locked_names)."""
    o, locked = {}, []
    def num(k, lo, hi):
        v = str(form.get(k) or "").strip()
        return max(lo, min(hi, int(float(v)))) if v not in ("", "0") else None
    flag = lambda k: str(form.get(k)).lower() in ("1", "true", "on", "yes")
    turbo_ok, exp_ok = "sb3_turbo" in owned, "sb3_export" in owned
    def gated(name, ok, val):
        if val in (None, False, ""): return
        if ok: o[name] = val
        else: locked.append(name)
    try:
        gated("fps", turbo_ok, num("fps", 10, 60)); gated("turbo", turbo_ok, flag("turbo")); gated("cloudLocal", turbo_ok, flag("cloudLocal"))
        w, h = num("stageWidth", 120, 1920), num("stageHeight", 90, 1080)
        if w and h and (w, h) != (480, 360): gated("stageWidth", turbo_ok, w); gated("stageHeight", turbo_ok, h)
        for k in ("accent", "background"):
            v = (form.get(k) or "").strip(); gated(k, turbo_ok, v if re.fullmatch(r"#[0-9a-fA-F]{6}", v) else None)
        gated("loadingText", turbo_ok, re.sub(r"[\r\n<>]", " ", (form.get("loadingText") or "").strip())[:60])
        gated("title", exp_ok, re.sub(r"[\r\n]", " ", (form.get("title") or "").strip())[:60])
        for k in ("pointerLock", "fullscreenButton", "autoplay"): gated(k, exp_ok, flag(k))
    except ValueError: pass
    return o, locked


@sb3_bp.route("/api/devlab/sb3/status")
def status():
    ok, why = available(); u = current_user(); own = set(u.get("app_unlocks", [])) if u else set()
    return jsonify({"available": ok, "reason": why, "turbo": "sb3_turbo" in own, "export": "sb3_export" in own})


@sb3_bp.route("/api/devlab/sb3/package", methods=["POST"])
@login_required
def package():
    u = current_user()
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to use the packager."}), 403
    ok, why = available()
    if not ok: return jsonify({"error": why}), 503
    f = request.files.get("file")
    if not f: return jsonify({"error": "Choose a .sb3 file."}), 400
    data = f.read(MAX_IN + 1); err = check_sb3(data)
    if err: return jsonify({"error": err}), 400
    if not _rate(u["username"]): return jsonify({"error": "You've packaged a lot of projects — try again in a bit."}), 429
    opts, locked = build_options(request.form, set(u.get("app_unlocks", [])))
    icon = request.files.get("icon")
    if icon and "sb3_export" in u.get("app_unlocks", []):
        ib = icon.read(400001)
        if len(ib) <= 400000 and (ib.startswith(b"\x89PNG") or ib.startswith(b"\xff\xd8\xff")): opts["iconBase64"] = base64.b64encode(ib).decode(); opts["iconMime"] = "image/png" if ib.startswith(b"\x89PNG") else "image/jpeg"
    elif icon: locked.append("icon")
    tmp = tempfile.mkdtemp(prefix="sb3_")
    try:
        inp, outp, optp = (os.path.join(tmp, n) for n in ("in.sb3", "out.html", "opts.json")); open(inp, "wb").write(data); open(optp, "w").write(json.dumps(opts))
        try: r = subprocess.run(["node", "--max-old-space-size=512", os.path.join(TOOL, "package-sb3.js"), inp, outp, optp], cwd=TOOL, capture_output=True, text=True, timeout=60, env={"PATH": os.environ.get("PATH", ""), "HOME": tmp})
        except subprocess.TimeoutExpired: return jsonify({"error": "Packaging took too long and was stopped."}), 504
        try: res = json.loads((r.stdout or "").strip().splitlines()[-1])
        except Exception: res = {"ok": False, "error": "The packager crashed."}
        if not res.get("ok") or not os.path.exists(outp): return jsonify({"error": "Couldn't package that project: " + str(res.get("error", "unknown error"))}), 422
        html = open(outp, "rb").read()
    finally: shutil.rmtree(tmp, ignore_errors=True)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", (opts.get("title") or os.path.splitext(f.filename or "project")[0] or "project"))[:50] or "project"
    from modules.engage import bump; bump(u, "ran_code")
    return Response(html, mimetype="text/html", headers={"Content-Disposition": f'attachment; filename="{name}.html"', "X-Locked-Options": ",".join(locked), "X-Content-Type-Options": "nosniff"})
