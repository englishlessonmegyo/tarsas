"""HTTP + SSE multiplayer server for Christmas Snakes & Ladders."""

from __future__ import annotations

import json
import mimetypes
import os
import queue
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from game_engine import GameEngine

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

ENGINE = GameEngine()


class AppHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, format: str, *args) -> None:
        # Keep console clean while still printing errors if needed
        if args and str(args[1]).startswith("5"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Teacher-Token")

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_cors_headers()
        self.end_headers()

    def _send_json(self, status: int, data: dict) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0 or length > 262144:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _serve_file(self, filepath: str) -> None:
        real_static = os.path.realpath(STATIC_DIR)
        real_target = os.path.realpath(filepath)
        if not real_target.startswith(real_static + os.sep) and real_target != real_static:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not os.path.isfile(real_target):
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        ctype, _ = mimetypes.guess_type(real_target)
        if real_target.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        elif real_target.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif real_target.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        with open(real_target, "rb") as f:
            content = f.read()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(content)

    def _handle_sse(self) -> None:
        self.send_response(HTTPStatus.OK)
        self._send_cors_headers()
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        q: queue.Queue = queue.Queue(maxsize=64)
        with ENGINE.lock:
            ENGINE.sse_listeners.append(q)
            init_state = ENGINE.get_public_state()

        try:
            init_msg = f"data: {json.dumps({'version': init_state['version'], 'state': init_state}, ensure_ascii=False)}\n\n".encode("utf-8")
            self.wfile.write(init_msg)
            self.wfile.flush()
            while True:
                try:
                    ver = q.get(timeout=12)
                    # Drain queued updates to send latest version
                    while not q.empty():
                        ver = q.get_nowait()
                    snap = ENGINE.get_public_state()
                    payload = f"data: {json.dumps({'version': snap['version'], 'state': snap}, ensure_ascii=False)}\n\n".encode("utf-8")
                    self.wfile.write(payload)
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
        except Exception:
            pass
        finally:
            with ENGINE.lock:
                if q in ENGINE.sse_listeners:
                    ENGINE.sse_listeners.remove(q)

    def do_GET(self) -> None:
        try:
            self._do_GET_inner()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            sys.stderr.write(f"GET error: {exc}\n")
            try:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Szerver hiba"})
            except Exception:
                pass

    def _do_GET_inner(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/health":
            self._send_json(HTTPStatus.OK, {"ok": True})
            return

        if path in ("/", "/index.html"):
            self._serve_file(os.path.join(STATIC_DIR, "index.html"))
            return
        if path in ("/tanar", "/tanar/", "/teacher", "/teacher/"):
            self._serve_file(os.path.join(STATIC_DIR, "teacher.html"))
            return
        if path in ("/kivetito", "/kivetito/", "/projector", "/projector/"):
            self._serve_file(os.path.join(STATIC_DIR, "projector.html"))
            return
        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            self._serve_file(os.path.join(STATIC_DIR, rel))
            return

        if path == "/api/events":
            self._handle_sse()
            return

        if path == "/api/state":
            qs = parse_qs(parsed.query)
            sid = (qs.get("studentId") or [None])[0]
            self._send_json(HTTPStatus.OK, ENGINE.get_public_state(sid))
            return

        if path == "/api/teacher/state":
            token = self.headers.get("X-Teacher-Token")
            if not ENGINE.is_valid_teacher(token):
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Tanári belépés szükséges."})
                return
            self._send_json(HTTPStatus.OK, ENGINE.get_teacher_state())
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        try:
            self._do_POST_inner()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            sys.stderr.write(f"POST error: {exc}\n")
            try:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Szerver hiba"})
            except Exception:
                pass

    def _do_POST_inner(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json_body()

        if path == "/api/join":
            student, err = ENGINE.join_student(
                body.get("name", ""),
                body.get("roomCode", "XMAS"),
                body.get("clientId"),
            )
            if err:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
            else:
                self._send_json(HTTPStatus.OK, {"student": student})
            return

        if path == "/api/focus":
            st, err = ENGINE.report_focus(
                body.get("studentId", ""),
                bool(body.get("fullscreen", False)),
                bool(body.get("focused", False)),
                str(body.get("reason", "heartbeat")),
            )
            if err:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": err})
            else:
                self._send_json(HTTPStatus.OK, {"student": st})
            return

        if path == "/api/roll":
            roll_info, err = ENGINE.roll_dice(body.get("studentId", ""))
            if err:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
            else:
                self._send_json(HTTPStatus.OK, {"roll": roll_info})
            return

        if path == "/api/answer":
            result, err = ENGINE.answer_question(
                body.get("studentId", ""),
                body.get("optionIndex"),
            )
            if err:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
            else:
                self._send_json(HTTPStatus.OK, {"result": result})
            return

        if path == "/api/teacher/login":
            token = ENGINE.login_teacher(str(body.get("pin", "")))
            if not token:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Hibás tanári PIN kód!"})
            else:
                self._send_json(HTTPStatus.OK, {"token": token})
            return

        if path == "/api/teacher/control":
            token = self.headers.get("X-Teacher-Token")
            if not ENGINE.is_valid_teacher(token):
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Tanári belépés szükséges."})
                return
            ok, msg = ENGINE.teacher_control(
                str(body.get("action", "")),
                body.get("payload") if isinstance(body.get("payload"), dict) else {},
            )
            if not ok:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": msg})
            else:
                self._send_json(HTTPStatus.OK, {"ok": True, "message": msg})
            return

        self.send_error(HTTPStatus.NOT_FOUND)


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 128

    def handle_error(self, request, client_address) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, TimeoutError, OSError)):
            return
        super().handle_error(request, client_address)


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    host = os.environ.get("HOST", "0.0.0.0")
    server = ReusableThreadingHTTPServer((host, port), AppHandler)
    print(f"Karácsonyi Kígyós-Létrás szerver elindult: http://localhost:{port}")
    print(f"  Diák oldal:     http://localhost:{port}/")
    print(f"  Kivetítő oldal: http://localhost:{port}/kivetito")
    print(f"  Tanári oldal:   http://localhost:{port}/tanar  (PIN: {ENGINE.teacher_pin})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSzerver leállítva.")
        server.shutdown()


if __name__ == "__main__":
    main()
