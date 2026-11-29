# PyInstaller spec for the PAI Windows desktop app (DESKTOP.md). build_windows.ps1 runs it twice: a one-folder build,
# then, with PAI_ONEFILE=1, a single PAI.exe. Only program files go in; .env, data and tests stay out.
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

onefile = os.environ.get("PAI_ONEFILE") == "1"
here = SPECPATH  # noqa: F821, set by PyInstaller
datas = [(os.path.join(here, src), dest) for src, dest in (
    ("index.html", "."), (".env.example", "."), ("icons", "icons"), ("templates", "templates"), ("skills", "skills"),
    ("itinerary_app/templates", "itinerary_app/templates"), ("itinerary_app/static", "itinerary_app/static"))]
binaries = []
# chat.py and pai_urls are loaded by name (ROOT_URLCONF, `import chat`), and Django imports the Places app, its
# migrations and so on by name at run time. Listed from the folder: collect_submodules cannot import this repo's app.
app_modules = {".".join(p.relative_to(here).with_suffix("").parts).removesuffix(".__init__")
               for p in Path(here, "itinerary_app").rglob("*.py")}
hiddenimports = ["chat", "pai_urls", *sorted(app_modules)]
for package in ("django", "graphify", "webview", "waitress", "pyzipper"):
    d, b, h = collect_all(package)
    datas, binaries, hiddenimports = datas + d, binaries + b, hiddenimports + h
datas += copy_metadata("graphifyy")  # graphify reads its own version from it

a = Analysis([os.path.join(here, "desktop.py")], pathex=[here], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, excludes=["tkinter"], noarchive=False)  # noqa: F821
pyz = PYZ(a.pure)  # noqa: F821
common = dict(name="PAI", debug=False, strip=False, upx=False, console=False)  # upx off: fewer antivirus false alarms
if onefile:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **common)  # noqa: F821
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **common)  # noqa: F821
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="PAI")  # noqa: F821
