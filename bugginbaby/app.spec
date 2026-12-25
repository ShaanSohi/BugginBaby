# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the BugginBaby lab-mode app (M-APP) — one offline executable per OS.

Build (per OS, after `pip install -r requirements.txt -r requirements-build.txt`):
    pyinstaller bugginbaby/app.spec

Produces dist/bugginbaby-app[.exe]. Running it boots the loopback server and opens the default browser.
Cross-platform: no OS-specific calls; the static assets + config are bundled as data. The GitHub Actions
matrix in .github/workflows/build.yml builds this on windows/macos/ubuntu.
"""
import os

from PyInstaller.utils.hooks import collect_all

# Anchor every source path to the repo root (the spec lives at <root>/bugginbaby/app.spec), so the build
# works regardless of the invoking CWD or PyInstaller's spec-relative path resolution.
ROOT = os.path.dirname(SPECPATH)


def _src(rel):
    return os.path.join(ROOT, rel)


# bundle the UI static + the embedded review SPA + the lab config, preserving package layout so
# Path(__file__).parent/"static" and _resource("config/...") resolve inside the one-file bundle.
datas = [
    (_src("bugginbaby/app/static"), "bugginbaby/app/static"),
    (_src("bugginbaby/review/static"), "bugginbaby/review/static"),
    (_src("config/lab_targets.yaml"), "config"),
    (_src("config/roster.yaml"), "config"),
]
binaries = []
# bugginbaby.__main__ is bundled so the frozen pipeline-passthrough (<exe> pipeline swarm …) can delegate
# to the governed CLI in the spawned child.
hiddenimports = ["bugginbaby.app.server", "bugginbaby.app.live", "bugginbaby.app.launch", "bugginbaby.__main__"]
for pkg in ("uvicorn", "fastapi", "starlette", "anyio", "click", "h11", "websockets"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    [_src("bugginbaby/app/__main__.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="bugginbaby-app",
    debug=False,
    strip=False,
    upx=False,
    console=True,          # prints the loopback URL; the browser opens automatically
    disable_windowed_traceback=False,
)
