import argparse
import os
import logging

import uvicorn

from app.storage.factory import storage_backend, storage_runtime


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare storage and launch Smart Pantry.")
    parser.add_argument("--storage", help="postgres, sqlite, mongo (mongodb), or neo4j")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.storage is not None:
        os.environ["PANTRY_STORAGE"] = args.storage

    try:
        backend = storage_backend()
        runtime = storage_runtime()
    except RuntimeError as error:
        parser.error(str(error))

    logging.disable(logging.CRITICAL)
    runtime.prepare()
    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, reload=True, access_log=False, log_config=None)


if __name__ == "__main__":
    main()
