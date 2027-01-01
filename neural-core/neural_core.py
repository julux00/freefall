#!/usr/bin/env python3
"""Neural Core : un cerveau 3D qui réagit aux actions de Claude Code.

  python neural_core.py install     ajoute les hooks à ~/.claude/settings.json
  python neural_core.py start       ouvre l'animation dans le navigateur
  python neural_core.py uninstall   retire les hooks

Aucune dépendance. Tout reste sur cette machine : le serveur n'écoute que sur
127.0.0.1 et ne reçoit ni tes messages, ni tes commandes, ni le contenu des fichiers.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import shutil
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("NEURAL_CORE_PORT", "4747"))
HEADER = "X-Neural-Core"
MAX_BODY = 4096

HOOK_EVENTS = [
    "SessionStart",
    "UserPromptSubmit",
    "PreToolUse",
    "PostToolUse",
    "PostToolUseFailure",
    "PermissionRequest",
    "SubagentStart",
    "SubagentStop",
    "PreCompact",
    "Stop",
    "SessionEnd",
]


def summarize(data: dict) -> dict:
    """Ne garde que le type d'action, l'outil et le nom du fichier (sans son chemin)."""
    out = {"event": str(data.get("hook_event_name", ""))[:40]}
    for source, target in (
        ("tool_name", "tool"),
        ("tool_use_id", "id"),
        ("agent_id", "agent"),
        ("session_id", "session"),
    ):
        if data.get(source):
            out[target] = str(data[source])[:120]
    tool_input = data.get("tool_input")
    if isinstance(tool_input, dict):
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if path:
            out["file"] = str(path).replace("\\", "/").rsplit("/", 1)[-1][:80]
    return out


def run_hook() -> None:
    """Appelé par Claude Code. Ne doit jamais le bloquer ni afficher quoi que ce soit."""
    try:
        event = summarize(json.loads(sys.stdin.buffer.read()))
        request = urllib.request.Request(
            f"http://127.0.0.1:{PORT}/event",
            data=json.dumps(event).encode(),
            headers={"Content-Type": "application/json", HEADER: "1"},
        )
        # Sans proxy : l'événement ne doit pas sortir de la machine.
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=1).close()
    except Exception:
        pass  # animation fermée : rien à faire


class Hub:
    """Diffuse chaque événement à toutes les pages ouvertes."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.clients: set[queue.Queue] = set()

    def join(self) -> queue.Queue:
        client: queue.Queue = queue.Queue(maxsize=500)
        with self.lock:
            self.clients.add(client)
        return client

    def leave(self, client: queue.Queue) -> None:
        with self.lock:
            self.clients.discard(client)

    def send(self, message: str) -> None:
        with self.lock:
            for client in self.clients:
                try:
                    client.put_nowait(message)
                except queue.Full:
                    pass


class Handler(BaseHTTPRequestHandler):
    hub: Hub

    def log_message(self, *args) -> None:
        pass

    def trusted(self) -> bool:
        # Un site web ne doit pas pouvoir lire les événements en se faisant passer pour localhost.
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def reply(self, status: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if not self.trusted():
            return self.reply(403)
        path = self.path.split("?", 1)[0]
        if path == "/":
            return self.reply(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/events":
            return self.stream()
        self.reply(404)

    def do_POST(self) -> None:
        # L'en-tête maison empêche une page d'un autre site d'envoyer de faux événements.
        if not self.trusted() or self.headers.get(HEADER) != "1" or self.path != "/event":
            return self.reply(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                return self.reply(413)
            event = json.loads(self.rfile.read(size))
            if not isinstance(event, dict):
                raise ValueError("objet attendu")
        except ValueError:
            return self.reply(400)
        self.hub.send(json.dumps(event))
        self.reply(204)

    def stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        client = self.hub.join()
        try:
            self.wfile.write(b": ok\n\n")
            self.wfile.flush()
            while True:
                try:
                    self.wfile.write(f"data: {client.get(timeout=15)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except OSError:
            pass  # page fermée
        finally:
            self.hub.leave(client)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Sous Windows, cette option laisserait deux serveurs partager le même port.
    allow_reuse_address = os.name != "nt"


def make_server(port: int = PORT) -> Server:
    handler = type("BoundHandler", (Handler,), {"hub": Hub()})
    return Server(("127.0.0.1", port), handler)


def start(open_browser: bool) -> int:
    url = f"http://127.0.0.1:{PORT}/"
    try:
        server = make_server()
    except OSError:
        print(f"Le port {PORT} est déjà pris. L'animation tourne peut-être déjà : {url}")
        return 1
    print(f"Neural Core : {url}   (Ctrl+C pour arrêter)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    return 0


def settings_path() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def hook_command() -> str:
    python, script = (Path(p).as_posix() for p in (sys.executable, HERE / "neural_core.py"))
    return f'"{python}" "{script}" hook'


def is_ours(hook: object) -> bool:
    command = str(hook.get("command", "")) if isinstance(hook, dict) else ""
    return "neural_core.py" in command and command.endswith(" hook")


def without_ours(settings: dict) -> dict:
    hooks = {}
    for event, groups in settings.get("hooks", {}).items():
        kept = []
        for group in groups:
            others = [hook for hook in group.get("hooks", []) if not is_ours(hook)]
            if others or not group.get("hooks"):
                kept.append({**group, "hooks": others} if "hooks" in group else group)
        if kept:
            hooks[event] = kept
    result = {key: value for key, value in settings.items() if key != "hooks"}
    if hooks:
        result["hooks"] = hooks
    return result


def configure(add: bool) -> int:
    path = settings_path()
    try:
        settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if not isinstance(settings, dict):
            raise ValueError("un objet JSON est attendu")
        updated = without_ours(settings)
    except (ValueError, AttributeError, TypeError) as error:
        print(f"{path} n'est pas lisible ({error}). Rien n'a été modifié.")
        return 1
    if add:
        hooks = updated.setdefault("hooks", {})
        for event in HOOK_EVENTS:
            hook = {"type": "command", "command": hook_command(), "timeout": 5}
            hooks.setdefault(event, []).append({"hooks": [hook]})
    if updated == settings:
        print("Rien à changer.")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_name(f"settings.json.neural-core-{time.strftime('%Y%m%d-%H%M%S')}.bak")
        shutil.copy2(path, backup)
        print(f"Copie de sauvegarde : {backup}")
    path.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Hooks {'ajoutés à' if add else 'retirés de'} {path}")
    if add:
        print("Relance Claude Code, puis : python neural_core.py start")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Un cerveau 3D qui réagit aux actions de Claude Code.")
    parser.add_argument("action", choices=["start", "install", "uninstall", "hook"])
    parser.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    args = parser.parse_args()
    if args.action == "hook":
        run_hook()
        return 0
    if args.action == "start":
        return start(not args.no_browser)
    return configure(add=args.action == "install")


if __name__ == "__main__":
    sys.exit(main())
