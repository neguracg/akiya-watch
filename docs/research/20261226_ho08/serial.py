"""全試験を1ファイル=1プロセスの直列で流す。usage: serial.py <repo> <outdir>。途中から再開できる（同じSHAの完了分だけ飛ばす）。"""
import ctypes, json, subprocess, sys, time, xml.etree.ElementTree as ET
from pathlib import Path
repo, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
FLAGS = subprocess.CREATE_NO_WINDOW
PY = "C:/Claude/30_akiya-watch/.venv/Scripts/python.exe"
class M(ctypes.Structure):
    _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tf", "af", "tv", "av", "x")]
def free():
    m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.ap / 2**30
def git(*a): return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, creationflags=FLAGS).stdout.strip()
def run(*a, log):
    with open(log, "w", encoding="utf-8") as f:
        return subprocess.run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", *a], cwd=repo, stdout=f, stderr=subprocess.STDOUT, creationflags=FLAGS).returncode
sha = git("rev-parse", "HEAD"); assert not git("status", "--porcelain"), "作業ツリーが汚れている"
assert run("--collect-only", "tests", log=out / "collect.txt") == 0
want = [l for l in (out / "collect.txt").read_text(encoding="utf-8").splitlines() if "::" in l]
budget = float(sys.argv[3]) if len(sys.argv) > 3 else 1e9; T0 = time.time(); N = 100
files = list(dict.fromkeys(l.split("::")[0] for l in want)); units = []
state = out / "state.json"; done = json.loads(state.read_text()) if state.exists() else {}
if done.get("sha") != sha: done = {"sha": sha, "files": {}}
for f in files:   # 大きいファイルは100件ずつに分ける（IDは収集した物そのまま）
    ids = [l for l in want if l.startswith(f + "::")]
    if len(ids) <= 150 or done["files"].get(f, {}).get("rc") == 0: units.append((f, ids, [f]))
    else: units += [(f"{f}#{k // N + 1}", ids[k:k + N], None) for k in range(0, len(ids), N)]
for name, ids, args in units:
    if done["files"].get(name, {}).get("rc") == 0: continue
    if time.time() - T0 > budget: print("時間の区切り。続きは再実行"); sys.exit(3)
    t = time.time()
    while free() < 1.2:
        if time.time() - T0 > budget: print(f"空きメモリ {free():.2f}GB。待ちのまま時間の区切り: {name}"); sys.exit(4)
        time.sleep(10)
    stem = Path(name.split("#")[0]).stem + ("_" + name.split("#")[1] if "#" in name else "")
    if args is None:
        lst = out / (stem + ".args"); lst.write_text("\n".join(ids), encoding="utf-8"); args = ["@" + str(lst)]
    x = out / (stem + ".xml"); x.unlink(missing_ok=True); t = time.time()
    rc = run(*args, f"--junitxml={x}", log=out / (stem + ".log"))
    s = ET.parse(x).getroot().find("testsuite").attrib if x.exists() else {}
    done["files"][name] = {"rc": rc, "sec": round(time.time() - t), "want": len(ids), **{k: int(s.get(k, -1)) for k in ("tests", "failures", "errors", "skipped")}}
    state.write_text(json.dumps(done, indent=1)); v = done["files"][name]; print(name, v["rc"], v["tests"], f'{v["sec"]}s', f"空き{free():.1f}GB", flush=True)
got = sum(done["files"][n]["tests"] for n, _, _ in units); bad = {n: done["files"][n] for n, i, _ in units if done["files"][n]["rc"] or done["files"][n]["skipped"] or done["files"][n]["tests"] != len(i)}
same = git("rev-parse", "HEAD") == sha and not git("status", "--porcelain")
print("SHA", sha, "収集", len(want), "実行", got, "失敗・skip・件数違い", bad, "HEAD不変", same)
sys.exit(0 if got == len(want) and not bad and same else 1)
