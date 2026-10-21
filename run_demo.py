"""Start the MeltWise demo.

    python run_demo.py                 # 12-hour shift in about 6 minutes
    python run_demo.py --speed 60      # slower, about 12 minutes
    python run_demo.py --paused        # start paused, press Play on the dashboard

Then open:
    Owner dashboard  http://localhost:8000/dashboard
    Operator tablet  http://localhost:8000/operator
(On a phone or tablet on the same Wi-Fi, use this laptop's IP instead of localhost.)
"""
import argparse
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import config  # noqa: E402
from server import serve  # noqa: E402


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "localhost"


def main():
    ap = argparse.ArgumentParser(description="MeltWise prototype demo")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--speed", type=int, default=config.DEFAULT_SPEED,
                    help="simulated seconds per real second (default %(default)s)")
    ap.add_argument("--seed", type=int, default=7, help="random seed for the simulator")
    ap.add_argument("--paused", action="store_true", help="start paused")
    args = ap.parse_args()

    httpd = serve(port=args.port, speed=args.speed, seed=args.seed, autoplay=not args.paused)
    ip = lan_ip()
    print("\n  MeltWise demo running")
    print(f"  Owner dashboard : http://localhost:{args.port}/dashboard")
    print(f"  Operator tablet : http://localhost:{args.port}/operator")
    if ip != "localhost":
        print(f"  From a phone    : http://{ip}:{args.port}/operator")
    print("  Press Ctrl+C to stop.\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")


if __name__ == "__main__":
    main()
