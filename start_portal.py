"""Start the local operator dashboard and its API."""
import json
import os
import subprocess
import sys
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from urllib.parse import urlsplit

root = Path(__file__).resolve().parent
routes = json.loads((root / "src/routes.json").read_text())
PORTAL_PATHS = {path for group in routes.values()
                for path in (group.values() if isinstance(group, dict) else group)}


class PortalHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = urlsplit(self.path).path.rstrip("/") or "/"
        if path in PORTAL_PATHS:
            self.path = "/index.html"
        elif (not path.startswith(("/assets/", "/api/"))
              and ("." not in path.rsplit("/", 1)[-1] or
                   ("text/html" in self.headers.get("Accept", "") and not Path(self.translate_path(self.path)).is_file()))):
            index = Path(self.directory) / "index.html"
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(index.stat().st_size))
            self.end_headers()
            return index.open("rb")
        return super().send_head()

    def list_directory(self, path):
        self.send_error(404)
        return None


if __name__ == "__main__":
    backend_host = os.getenv("UZBRIDGE_API_HOST", "127.0.0.1")
    handler = partial(PortalHandler, directory=str(root / "dist"))
    with ThreadingHTTPServer(("127.0.0.1", 5173), handler) as server:
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                                "--host", backend_host, "--port", "8000"], cwd=root / "backend")
        try:
            import time
            import socket
            for _ in range(150):
                if api.poll() is not None:
                    raise SystemExit("Backend ishga tushmadi. Yuqoridagi xatoni tekshiring.")
                try:
                    with socket.create_connection((backend_host if backend_host != "0.0.0.0" else "127.0.0.1", 8000), timeout=.2):
                        break
                except OSError:
                    time.sleep(.2)
            else:
                raise SystemExit("Backend ishga tushish vaqti tugadi.")
            print("Operator paneli http://127.0.0.1:5173", flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            api.terminate()
            api.wait()
