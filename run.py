"""Start ParcelHub:  python run.py   (options: --port 8787 --host 0.0.0.0)"""
import argparse
import logging
import socket

import uvicorn

from server import __version__
from server.main import app, ensure_setup_code


def lan_addresses() -> list[str]:
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


def main():
    ap = argparse.ArgumentParser(description="ParcelHub package tracker")
    ap.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = reachable from your Wi-Fi; 127.0.0.1 = this computer only")
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    print(f"\n  ParcelHub {__version__}")
    print(f"  This computer:  http://localhost:{args.port}")
    if args.host == "0.0.0.0":
        for ip in lan_addresses():
            tag = "  (Tailscale)" if ip.startswith("100.") else ""
            print(f"  Phone on Wi-Fi: http://{ip}:{args.port}{tag}")
    code = ensure_setup_code()
    if code:
        print(f"\n  FIRST RUN - setup code: {code}")
        print("  Open the app and type this code to create your password.\n")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
