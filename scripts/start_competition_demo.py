"""Start the offline judging workspace in its own local database."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webapp"))


def identity(url):
    try:
        with urllib.request.urlopen(url + "/api/status", timeout=2) as response:
            return json.load(response)
    except (OSError, ValueError, urllib.error.URLError):
        return {}


def main():
    import engine
    import uvicorn
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8108, choices=range(1, 65536), metavar="PORT")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    build = engine.runtime_build_identity()["id"]

    def ours():
        state = identity(url)
        return state.get("competition_demo") is True and state.get("build", {}).get("id") == build

    def open_demo():
        print("决赛案例  " + url + "/showcase", flush=True)
        if not args.no_browser:
            webbrowser.open(url + "/showcase")

    if ours():
        open_demo()
        return 0
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", args.port))
        sock.listen(128)
    except OSError:
        print(f"端口 {args.port} 已有其他实例。可关闭原实例或使用 --port 选择空闲端口。", file=sys.stderr)
        sock.close()
        return 1
    os.environ["YANZHENG_COMPETITION_DEMO"] = "1"
    os.environ["YANZHENG_DB_PATH"] = str(ROOT / "tmp" / "competition-demo" / "research.db")

    def when_ready():
        for _ in range(80):
            if ours():
                open_demo()
                return
            time.sleep(.25)

    threading.Thread(target=when_ready, daemon=True).start()
    try:
        uvicorn.Server(uvicorn.Config("app:app", log_level="warning")).run(sockets=[sock])
    finally:
        sock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
