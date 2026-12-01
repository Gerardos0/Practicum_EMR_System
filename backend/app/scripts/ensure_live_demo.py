"""Bring the demo data on an existing database up to date. Runs at API startup."""
import asyncio
import traceback

from app.db.session import engine
from app.scripts.seed import ensure_live_demo


def main() -> None:
    async def _run() -> None:
        try:
            await ensure_live_demo()
        finally:
            await engine.dispose()

    try:
        asyncio.run(_run())
    except Exception:  # noqa: BLE001 - demo data must never stop the API from starting
        traceback.print_exc()
        print("Live demo update failed; the API starts anyway with the data as it was.")


if __name__ == "__main__":
    main()
