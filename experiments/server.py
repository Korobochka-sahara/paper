import socket
import sys
from pathlib import Path

import uvicorn

from app.storage.factory import storage_runtime

if __name__ == "__main__":
    storage_runtime().prepare()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        Path(sys.argv[1]).write_text(str(sock.getsockname()[1]))
        server = uvicorn.Server(uvicorn.Config("app.main:app", access_log=False))
        server.run(sockets=[sock])
