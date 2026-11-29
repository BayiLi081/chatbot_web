"""PAI as a Windows desktop app. Django runs inside this process under Waitress, on 127.0.0.1 and a free port chosen by
the OS, and is shown in a WebView2 window (pywebview). Settings, data and logs live in %LOCALAPPDATA%\\PAI (or PAI_HOME),
never in the program folder. Run from source: python desktop.py. Build: build_windows.ps1. The web app
(python chat.py runserver) is unchanged."""
import ctypes
import hashlib
import http.cookiejar
import logging
import os
import re
import runpy
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path

APP = "PAI"
TITLE = "PAI — Personal Assistant AI"
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))  # read-only program files
WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"
WEBVIEW2_KEY = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 127.0.0.1 never goes through a system proxy


def app_home():
    return Path(os.environ.get("PAI_HOME") or Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP)


def message(text):
    """An error the user can see: the built app has no console."""
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, text, APP, 0x10)
    else:
        print(text, file=sys.stderr)


def run_graphify():
    """chat.py runs the knowledge-graph CLI as `sys.executable -m graphify ...`; in the built app that is PAI.exe."""
    for fd, name in enumerate(("stdin", "stdout", "stderr")):
        if getattr(sys, name) is None:  # a windowed build has no console streams: use the pipes chat.py passed in
            try:
                setattr(sys, name, open(fd, "r" if fd == 0 else "w", encoding="utf-8", errors="replace", closefd=False))
            except OSError:
                setattr(sys, name, open(os.devnull, "r" if fd == 0 else "w"))
    sys.argv = ["graphify", *sys.argv[3:]]
    runpy.run_module("graphify", run_name="__main__", alter_sys=True)


def configure(home):
    """Point PAI at its per-user folder before chat.py reads its settings."""
    (home / "logs").mkdir(parents=True, exist_ok=True)
    env = home / ".env"
    if not env.exists():  # the documented template with every setting switched off, so the defaults apply until edited
        lines = (BUNDLE / ".env.example").read_text(encoding="utf-8").splitlines(True)
        env.write_text("# PAI desktop settings. To use a setting, delete the '# ' in front of it, then restart PAI.\n"
                       + "".join(l if l.startswith("#") or not l.strip() else "# " + l for l in lines), encoding="utf-8")
    os.environ["PAI_ENV_FILE"] = str(env)  # chat.py loads it, and saves Notes passwords there
    if not re.search(r"^\s*DATA_DIR\s*=\s*[^\s#]", env.read_text(encoding="utf-8-sig"), re.M):
        os.environ.setdefault("DATA_DIR", str(home / "data"))


def end_children_with_us():
    """Put PAI in a Windows job that ends its child processes (graph builds, WebView2) whenever PAI ends, even if killed."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    job, info = k32.CreateJobObjectW(None, None), (ctypes.c_byte * 144)()  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, x64
    ctypes.c_uint32.from_buffer(info, 16).value = 0x2000  # LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (job and k32.SetInformationJobObject(job, 9, info, 144) and k32.AssignProcessToJobObject(job, k32.GetCurrentProcess())):
        logging.warning("Could not tie child processes to PAI (error %s)", ctypes.get_last_error())
    return job  # never closed: Windows closes it when PAI exits, which ends the job's processes


def first_instance(home):
    """One PAI per data folder: two would overwrite each other's saves."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    mutex = k32.CreateMutexW(None, False, "Local\\PAI-" + hashlib.sha256(str(home).lower().encode()).hexdigest()[:32])
    return mutex if ctypes.get_last_error() != 183 else None  # 183: ERROR_ALREADY_EXISTS


def webview2_installed():
    import winreg
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\" + WEBVIEW2_KEY),
                      (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + WEBVIEW2_KEY), (winreg.HKEY_CURRENT_USER, "Software\\" + WEBVIEW2_KEY)):
        try:
            with winreg.OpenKey(root, key) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def bind_local(home):
    """A socket on 127.0.0.1 only, at a port fixed for this data folder: the page's origin then stays the same between
    launches, and with it its saved settings (sidebar, Emailer name) and the microphone permission. If that port is
    taken, the next few, then any free one."""
    base = 20000 + int(hashlib.sha256(str(home).lower().encode()).hexdigest(), 16) % 10000  # below Windows' dynamic ports
    for port in [*range(base, base + 10), 0]:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name == "nt":  # never share a port that another program holds
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", port))
            if port != base:
                logging.warning("Port %s was taken; using %s, so the page's saved settings start afresh", base, sock.getsockname()[1])
            return sock
        except OSError:
            sock.close()
    raise RuntimeError("No local port is free.")


def start_server():
    """Django from chat.py, as `python chat.py runserver` sets it up, under Waitress on 127.0.0.1. Returns (server, url)."""
    import chat  # configures Django and reads the .env
    import django
    import waitress
    django.setup()
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    chat.USER_DATA.mkdir(parents=True, exist_ok=True)
    db = Path(connection.settings_dict["NAME"])
    executor = MigrationExecutor(connection)
    if db.is_file() and db.stat().st_size and executor.migration_plan(executor.loader.graph.leaf_nodes()):
        shutil.copy2(db, db.with_name(f"{db.name}.before-upgrade-{time.strftime('%Y%m%d-%H%M%S')}.bak"))  # a newer PAI
    call_command("migrate", interactive=False, verbosity=0)
    # 16 threads, as chat streams and graph builds each hold one for a while
    server = waitress.create_server(get_wsgi_application(), sockets=[bind_local(app_home())], threads=16,
                                    max_request_body_size=chat.ARCHIVE_MAX_BYTES + 2**24)  # project imports reach 2 GB
    threading.Thread(target=server.run, name="waitress", daemon=True).start()
    url, deadline = f"http://127.0.0.1:{server.effective_port}/", time.monotonic() + 30
    while True:
        try:
            with LOCAL.open(url, timeout=5) as r:
                if r.status == 200:
                    return server, url
        except OSError:
            if time.monotonic() > deadline:
                raise RuntimeError(f"The local server did not answer at {url}.")
            time.sleep(0.1)


def self_check(url):
    """PAI.exe --check: the built app's main paths without a window, for the build script and clean-machine tests."""
    jar = http.cookiejar.CookieJar()
    web = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))
    def call(path, data=None, kind="application/json"):
        token = next((c.value for c in jar if c.name == "csrftoken"), "")
        req = urllib.request.Request(url + path, data, {"X-CSRFToken": token, "Content-Type": kind} if data else {})
        with web.open(req, timeout=60) as r:
            return r.read()
    import json
    import pymupdf
    import chat
    results = []
    def check(name, fn):
        try:
            fn()
            results.append(f"ok    {name}")
        except Exception as e:
            results.append(f"FAIL  {name}: {e!r}")
    check("page, icons and static files", lambda: all([b"PAI" in call(""), b"<svg" in call("icons/mic.svg"),
                                                       call("static/itinerary_app/css/app.css")]) or 1 / 0)
    check("Places page and database", lambda: call("travel/"))
    name = "Check " + uuid.uuid4().hex[:6]
    check("to-do saved and read back", lambda: name in json.loads(call("api/todos", json.dumps(
        {"title": "Task", "project": name}).encode()))["project"] and any(t["project"] == name for t in json.loads(call("api/todos"))) or 1 / 0)
    def upload():
        body = (b"--B\r\nContent-Disposition: form-data; name=\"file\"; filename=\"r\xc3\xa9sum\xc3\xa9.mp3\"\r\n\r\nID3-check\r\n--B--\r\n")
        f = json.loads(call(f"api/notes/files?project={urllib.parse.quote(name)}", body, "multipart/form-data; boundary=B"))
        assert call(f"api/notes/files/{f['id']}?project={urllib.parse.quote(name)}") == b"ID3-check"
    check("project file upload and download", upload)
    def export():
        call("api/notes/locks", json.dumps({"project": name, "password": "pw"}).encode())
        zipped = call("api/project-export", json.dumps({"name": name, "password": "pw"}).encode())
        assert zipped[:2] == b"PK" and b"Task" not in zipped  # encrypted
    check("protected project export (AES)", export)
    def pdf():
        with pymupdf.open() as doc:
            doc.new_page().insert_text((72, 72), "Radius study")
            assert "Radius study" in chat.extract_chunks(doc.tobytes())[1][0]["text"]
    check("PDF text extraction", pdf)
    check("graph tool runs as a child process", lambda: subprocess.run([sys.executable, "-m", "graphify", "--help"],
          capture_output=True, text=True, timeout=120, check=True).stdout.strip() or 1 / 0)
    report = "\n".join(results)
    (app_home() / "logs" / "check.txt").write_text(report + "\n", encoding="utf-8")
    logging.info("Self-check:\n%s", report)
    return 1 if "FAIL" in report else 0


def main():
    home = app_home()
    configure(home)
    log = open(home / "logs" / "pai.log", "a", encoding="utf-8", buffering=1)
    sys.stdout, sys.stderr = sys.stdout or log, sys.stderr or log  # a windowed build has no console
    logging.basicConfig(stream=log, level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)
    check = "--check" in sys.argv
    try:
        if check and "PAI_HOME" not in os.environ:
            raise RuntimeError("--check writes test records: set PAI_HOME to an empty test folder first.")
        if os.name == "nt":
            job = end_children_with_us()  # noqa: F841, kept for the life of the process
            if not (mutex := first_instance(home)):  # noqa: F841
                message("PAI is already running.")
                return 1
            if not check and not webview2_installed():
                message("PAI needs the Microsoft Edge WebView2 Runtime, which Windows 11 includes. Install the "
                        f"Evergreen Runtime from {WEBVIEW2_URL} (opening now), then start PAI again.")
                webbrowser.open(WEBVIEW2_URL)
                return 1
        server, url = start_server()
        logging.info("PAI %s serving %s; data in %s", "checking" if check else "started", url, os.environ.get("DATA_DIR"))
        if check:
            return self_check(url)
        import webview
        webview.settings["ALLOW_DOWNLOADS"] = True  # exports and downloads go through a Save dialog
        webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False
        webview.create_window(TITLE, url, width=1280, height=860, min_size=(800, 560))
        # debug keeps the browser's context menu (copy, paste, spelling), keys (find, reload, print, zoom) and DevTools
        webview.start(lambda: logging.getLogger("pywebview").setLevel(logging.INFO), gui="edgechromium", debug=True,
                      private_mode=False, storage_path=str(home / "webview"))  # keeps cookies and browser storage
        server.close()
        logging.info("PAI closed")
        return 0
    except Exception:
        logging.exception("PAI failed")
        if not check:
            message(f"PAI could not start:\n\n{traceback.format_exc(limit=4)}\nThe log is {home / 'logs' / 'pai.log'}")
        return 1


if __name__ == "__main__":
    if sys.argv[1:3] == ["-m", "graphify"]:
        run_graphify()
    else:
        code = main()
        logging.shutdown()
        os._exit(code)  # ends open request threads too; every save in PAI is an atomic file replace
