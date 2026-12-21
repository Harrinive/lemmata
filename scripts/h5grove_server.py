#!/usr/bin/env python3
"""Loopback-safe FastAPI h5grove slice server for zero-download multi-GB HDF5 inspection.

Run with:
    uv run --with "h5grove[fastapi]" --with uvicorn python scripts/h5grove_server.py /path/to/data
"""

from __future__ import annotations

import argparse
from pathlib import Path


def build_app(base_dir: Path):
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from h5grove import fastapi_utils as h5_fastapi

    h5_fastapi.settings.base_dir = str(base_dir.resolve())

    app = FastAPI(title="lemmata h5grove slice server")
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^(https?://(127\.0\.0\.1|localhost)(:\d+)?|vscode-webview://.+)$",
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.include_router(h5_fastapi.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "base_dir": h5_fastapi.settings.base_dir}

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local h5grove HDF5 slice server.")
    parser.add_argument("base_dir", type=Path, help="Root directory containing HDF5 files")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8888, help="Bind port (default: 8888)")
    args = parser.parse_args()

    import uvicorn

    app = build_app(args.base_dir)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
