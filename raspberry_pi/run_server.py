"""Run the shared WLED application on Raspberry Pi OS Lite."""
import fcntl
import logging
import os
from pathlib import Path
import sys
import threading

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
import app


def configure():
    app.WLED_IP = os.environ.get("WLED_IP", app.WLED_IP)
    app.WLED_URL = f"http://{app.WLED_IP}/json/state"
    app.TIMEZONE = os.environ.get("TIMEZONE", app.TIMEZONE)
    app.TRUST_CLOUDFLARE = os.environ.get("TRUST_CLOUDFLARE", "0") == "1"
    if app.TRUST_CLOUDFLARE and os.environ.get("HOST", "127.0.0.1") not in ('127.0.0.1', '::1'):
        raise ValueError("Cloudflare header trust requires a loopback listener")
    app.DB_FILE = str(Path(os.environ.get("DB_FILE", app.DB_FILE)).expanduser().resolve())
    app.validate_config()


def main():
    from waitress import serve

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    configure()
    # Keep one Pi launcher per database, including manually launched copies.
    # The OS releases the lock if the process exits or the Pi reboots.
    with open(app.DB_FILE + ".lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another Pi server is already using this database.")
        app.init_database()
        threading.Thread(target=app.message_worker, daemon=True, name="wled-playback").start()
        host = os.environ.get("HOST", "127.0.0.1")
        port = int(os.environ.get("PORT", "5000"))
        logging.info("Serving on http://%s:%s/ledmessageboard; WLED=%s", host, port, app.WLED_IP)
        serve(app.app, host=host, port=port, threads=4)


if __name__ == "__main__":
    main()
