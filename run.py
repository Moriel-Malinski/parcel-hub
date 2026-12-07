"""Start ParcelHub:  python run.py   (options: --port 8787 --host 0.0.0.0 --no-browser)"""
import argparse
import logging
import threading
import time
import webbrowser

import uvicorn

from server import __version__
from server.main import app, ensure_setup_code
from server.netinfo import is_tailscale, lan_addresses


def main():
    ap = argparse.ArgumentParser(description="ParcelHub package tracker")
    ap.add_argument("--host", default="0.0.0.0",
                    help="0.0.0.0 = reachable from your Wi-Fi; 127.0.0.1 = this computer only")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser on start")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    local = f"http://localhost:{args.port}"
    print(f"\n  ParcelHub {__version__}")
    print(f"  This computer:  {local}")
    if args.host == "0.0.0.0":
        for ip in lan_addresses():
            tag = "  (Tailscale)" if is_tailscale(ip) else ""
            print(f"  Phone:          http://{ip}:{args.port}{tag}")
    code = ensure_setup_code()
    if code:
        print(f"\n  FIRST RUN - setup code: {code}")
        print("  Open the app and type this code to create your password.")
    print("\n  Keep this window open while you use ParcelHub. Close it to stop.\n")

    if not args.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(local)), daemon=True).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
