"""Backend process owned by the native Mingle window."""
import os
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PREFERRED_PORT = 18231


def serve(on_ready):
    with socket.socket() as listener:
        try:
            listener.bind(('127.0.0.1', PREFERRED_PORT))
        except OSError:
            # 端口被占用时退到随机端口，避免整个客户端起不来
            listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        token = secrets.token_urlsafe(32)
        # Set the port before importing api to restrict Host and Origin.
        os.environ["MINGLE_BIND_PORT"] = str(port)

        import uvicorn
        from api import app

        app.state.session_token = token
        server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, proxy_headers=False))

        def announce():
            while not server.started:
                time.sleep(.05)
            on_ready(port, token)

        threading.Thread(target=announce, daemon=True).start()
        server.run(sockets=[listener])


def notify_native(port: int, token: str):
    ready = Path(sys.argv[1])
    temp = ready.with_suffix('.tmp')
    temp.write_text(f"{port}\n{token}\n", encoding='ascii')
    temp.replace(ready)


if __name__ == '__main__':
    os.chdir(ROOT)
    (ROOT / 'logs').mkdir(exist_ok=True)
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = (ROOT / 'logs' / 'desktop.log').open('a', encoding='utf-8', buffering=1)
    from rebuild.credential import configure_cloud
    configure_cloud(False)
    serve(notify_native)
