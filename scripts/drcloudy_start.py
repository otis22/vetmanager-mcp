"""Start the EU worker only with one explicitly trusted Docker gateway."""

from ipaddress import IPv4Address, IPv4Network
import os
from pathlib import Path
import sys


_PRIVATE_NETWORKS = tuple(
    IPv4Network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def proxy_ipv4(value: str) -> str:
    """Accept an exact RFC1918 address for the trusted host Nginx hop."""
    try:
        address = IPv4Address(value)
    except ValueError as exc:
        raise ValueError("DRCLOUDY_PROXY_IPV4 must be one private IPv4 address.") from exc
    if not any(address in network for network in _PRIVATE_NETWORKS):
        raise ValueError("DRCLOUDY_PROXY_IPV4 must be one private IPv4 address.")
    return str(address)


def proxy_gateway(value: str, routes: str) -> str:
    """Verify that the expected proxy is the container's actual default gateway."""
    address = proxy_ipv4(value)
    gateways = set()
    for line in routes.splitlines()[1:]:
        _interface, destination, gateway, flags, *_rest = line.split()
        if destination == "00000000" and int(flags, 16) & 0x3 == 0x3:
            gateways.add(str(IPv4Address(bytes.fromhex(gateway)[::-1])))
    if gateways != {address}:
        raise ValueError("DRCLOUDY_PROXY_IPV4 does not match the container default gateway.")
    return address


def main() -> None:
    control = Path("/run/drcloudy-control")
    if not control.is_dir() or not os.access(control, os.X_OK):
        raise SystemExit("DrCloudy pilot control directory is inaccessible.")
    if (control / "stopped").exists():
        raise SystemExit("DrCloudy pilot is stopped.")
    try:
        address = proxy_gateway(os.environ.get("DRCLOUDY_PROXY_IPV4", ""),
                                Path("/proc/net/route").read_text())
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
    os.environ["FORWARDED_ALLOW_IPS"] = address
    os.environ["WEB_TRUSTED_PROXY_IPS"] = address
    os.execv(sys.executable, (sys.executable, "server.py"))


if __name__ == "__main__":
    main()
