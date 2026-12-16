"""Ingyenes indító szkript: elindítja a szervert és egy publikus HTTPS alagutat
(cloudflared vagy SSH localhost.run), hogy a diákok más hálózatról
(mobilnet, otthoni Wi-Fi) is könnyedén elérjék a Karácsonyi Kígyós-Létrás játékot.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TUNNEL_FILE = os.path.join(BASE_DIR, "tunnel_url.txt")
PID_FILE = os.path.join(BASE_DIR, ".running_pids")


def _cleanup_files() -> None:
    for path in (TUNNEL_FILE, PID_FILE):
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


def _save_pids(pids: list[int]) -> None:
    try:
        with open(PID_FILE, "w", encoding="utf-8") as f:
            for p in pids:
                if p:
                    f.write(f"{p}\n")
    except OSError:
        pass


def _wait_for_tunnel_ready(url: str, stop_event: threading.Event, timeout: float = 25.0) -> bool:
    """Wait until the generated trycloudflare DNS resolves and /health responds."""
    host = urlparse(url).hostname or ""
    deadline = time.time() + timeout
    while time.time() < deadline and not stop_event.is_set():
        try:
            socket.getaddrinfo(host, 443)
            with urllib.request.urlopen(f"{url}/health", timeout=3) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(1.5)
    return False


def _save_tunnel_url(url: str, port: int, stop_event: threading.Event) -> None:
    print(f"\n⏳ Publikus cím létrehozva ({url}), DNS élesítés ellenőrzése...", flush=True)
    ready = _wait_for_tunnel_ready(url, stop_event)
    with open(TUNNEL_FILE, "w", encoding="utf-8") as f:
        f.write(url)
    print("\n" + "*" * 66)
    if ready:
        print("  ✅ PUBLIKUS LINK ÉLES ÉS ELÉRHETŐ (MÁS HÁLÓZATRÓL IS):")
    else:
        print("  ⚠️ PUBLIKUS LINK LÉTREHOZVA (várj 5-10 mp-et, ha a DNS még frissül):")
    print(f"  Diákoknak:    {url}/")
    print(f"  Kivetítőre:   http://localhost:{port}/kivetito  (vagy {url}/kivetito)")
    print(f"  Tanári oldal: http://localhost:{port}/tanar     (vagy {url}/tanar | Jelszó: imi123)")
    print("  Leállítás:    Ctrl+C vagy leallitas.command")
    print("*" * 66 + "\n", flush=True)


def run_tunnel_loop(port: int, stop_event: threading.Event, state: dict) -> None:
    cloudflared = shutil.which("cloudflared") or (
        "/opt/homebrew/bin/cloudflared" if os.path.exists("/opt/homebrew/bin/cloudflared") else None
    )
    url_re_cf = re.compile(r"(https://[a-zA-Z0-9-]+\.trycloudflare\.com)")
    url_re_lhr = re.compile(r"(https://(?!admin\.|www\.)[a-zA-Z0-9.-]+\.lhr\.life)")

    while not stop_event.is_set():
        if cloudflared:
            cmd = [cloudflared, "tunnel", "--protocol", "http2", "--url", f"http://localhost:{port}"]
            url_re = url_re_cf
        else:
            cmd = [
                "ssh",
                "-o", "StrictHostKeyChecking=no",
                "-o", "UserKnownHostsFile=/dev/null",
                "-o", "ServerAliveInterval=30",
                "-o", "ServerAliveCountMax=3",
                "-o", "ExitOnForwardFailure=yes",
                "-T",
                "-R", f"80:localhost:{port}",
                "nokey@localhost.run",
            ]
            url_re = url_re_lhr

        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            state["tun_proc"] = proc
            _save_pids([os.getpid(), state["srv_pid"], proc.pid])
        except Exception as exc:
            print(f"Alagút indítási hiba: {exc}", flush=True)
            time.sleep(3)
            continue

        assert proc.stdout is not None
        announced = False
        for line in proc.stdout:
            if stop_event.is_set():
                break
            m = url_re.search(line)
            if m and not announced:
                announced = True
                threading.Thread(
                    target=_save_tunnel_url,
                    args=(m.group(1), port, stop_event),
                    daemon=True,
                ).start()

        if proc.poll() is None:
            proc.terminate()
        state["tun_proc"] = None
        if not stop_event.is_set():
            print("Alagút megszakadt, újracsatlakozás 3 mp múlva...", flush=True)
            time.sleep(3)


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    use_tunnel = "--no-tunnel" not in sys.argv
    _cleanup_files()

    srv = subprocess.Popen([sys.executable, os.path.join(BASE_DIR, "server.py")])
    state: dict = {"srv_pid": srv.pid, "tun_proc": None}
    _save_pids([os.getpid(), srv.pid])
    time.sleep(0.8)

    stop_event = threading.Event()
    if use_tunnel:
        print("Ingyenes publikus HTTPS alagút indítása...", flush=True)
        t = threading.Thread(target=run_tunnel_loop, args=(port, stop_event, state), daemon=True)
        t.start()

    def _shutdown(*_args) -> None:
        stop_event.set()
        if state.get("tun_proc") and state["tun_proc"].poll() is None:
            state["tun_proc"].terminate()
        if srv.poll() is None:
            srv.terminate()
        _cleanup_files()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        srv.wait()
    finally:
        _shutdown()


if __name__ == "__main__":
    main()
