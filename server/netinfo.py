"""Addresses where this computer can be reached (Wi-Fi / LAN / Tailscale)."""
import socket


def lan_addresses() -> list[str]:
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # no packet is sent; this just picks the outgoing interface
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith(("127.", "169.254.")))


def is_tailscale(ip: str) -> bool:
    try:
        a, b = (int(x) for x in ip.split(".")[:2])
    except ValueError:
        return False
    return a == 100 and 64 <= b <= 127  # Tailscale uses 100.64.0.0/10


def addresses(port: int) -> dict:
    ips = lan_addresses()
    return {
        "hostname": socket.gethostname(),
        "wifi": [f"http://{ip}:{port}" for ip in ips if not is_tailscale(ip)],
        "tailscale": [f"http://{ip}:{port}" for ip in ips if is_tailscale(ip)],
        "tailscale_name": f"http://{socket.gethostname().lower()}:{port}",
    }
