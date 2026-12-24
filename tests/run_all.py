#!/usr/bin/env python3
"""Run every B-Chat1493 test suite and print a summary.
Usage:  python tests/run_all.py            # everything
        python tests/run_all.py s16 creator  # only suites whose file name contains one of the words
Python suites each get a fresh temporary data directory. JavaScript suites need `cd tests && npm install` once (jsdom)."""
import glob, os, re, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); DATA = os.environ.get("BCHAT_TEST_DATA", "/tmp/bchat_test_data")
words = [a.lower() for a in sys.argv[1:]]
want = lambda p: not words or any(w in os.path.basename(p).lower() for w in words)
rows, bad = [], 0
def tally(out): return len(re.findall(r"^PASS ", out, re.M)), len(re.findall(r"^FAIL ", out, re.M)), len(re.findall(r"^Traceback", out, re.M))
for p in sorted(glob.glob(os.path.join(HERE, "py", "*.py"))):
    if not want(p): continue
    shutil.rmtree(DATA, ignore_errors=True); os.makedirs(DATA)
    t0 = time.time(); r = subprocess.run([sys.executable, "-u", p], capture_output=True, text=True, cwd=ROOT, env={**os.environ, "BCHAT_TEST_DATA": DATA}, timeout=600)
    ps, fl, tb = tally(r.stdout + r.stderr); rows.append((os.path.relpath(p, HERE), ps, fl, tb, time.time() - t0))
    if fl or tb or r.returncode: bad += 1; print("\n".join(l for l in r.stdout.splitlines() if l.startswith("FAIL"))); tb and print("\n".join(r.stderr.splitlines()[-6:]))
for p in sorted(glob.glob(os.path.join(HERE, "js", "*.js"))):
    if not want(p): continue
    t0 = time.time(); r = subprocess.run(["node", p], capture_output=True, text=True, cwd=HERE, timeout=600)
    ps, fl, tb = tally(r.stdout); rows.append((os.path.relpath(p, HERE), ps, fl, 0, time.time() - t0))
    if fl or r.returncode: bad += 1; print("\n".join(l for l in r.stdout.splitlines() if l.startswith("FAIL")) or (r.stdout + r.stderr)[-600:])
print(f"\n{'suite':28} {'pass':>5} {'fail':>5} {'tracebacks':>10} {'secs':>6}")
for n, ps, fl, tb, s in rows: print(f"{n:28} {ps:5} {fl:5} {tb:10} {s:6.1f}")
print(f"\nTOTAL: {sum(r[1] for r in rows)} passed, {sum(r[2] for r in rows)} failed across {len(rows)} suites")
sys.exit(1 if bad else 0)
