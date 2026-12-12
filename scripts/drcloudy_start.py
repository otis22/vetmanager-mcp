"""Start the EU worker only with one explicitly trusted Docker gateway."""

from ipaddress import IPv4Address, IPv4Network
import os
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


def main() -> None:
    try:
        address = proxy_ipv4(os.environ.get("DRCLOUDY_PROXY_IPV4", ""))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    os.environ["FORWARDED_ALLOW_IPS"] = address
    os.environ["WEB_TRUSTED_PROXY_IPS"] = address
    os.execv(sys.executable, (sys.executable, "server.py"))


if __name__ == "__main__":
    main()
