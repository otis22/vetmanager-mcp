"""Opt-in registration hints derived from a confirmed clinic routing list."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import host_resolver
from custom_clinic_hosts import strict_account_key_for_custom_host
from domain_validation import DOMAIN_PATTERN
from host_validation import ALLOWED_HOST_SUFFIXES

MAX_ADDRESS_LENGTH = 512
_DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_PUBLIC_SUFFIXES = (*ALLOWED_HOST_SUFFIXES, "vetmanager.ru")
REGION_LABELS = {"ru": "Vetmanager MCP", "eu": "DrCloudy"}


def _address_host(value: object, *, bare_origin: bool = False) -> str | None:
    if not isinstance(value, str) or len(value) > MAX_ADDRESS_LENGTH:
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in value) or "\\" in value:
        return None
    value = value.strip()
    if not bare_origin and "://" not in value:
        value = f"https://{value}"
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").lower()
        if (parts.scheme != "https" or parts.netloc.lower() != host
                or len(host) > 253 or "." not in host
                or host.rsplit(".", 1)[-1].isdigit()
                or not all(_DNS_LABEL.fullmatch(label) for label in host.split("."))):
            return None
        if bare_origin and (parts.path not in ("", "/") or parts.query or parts.fragment
                            or "?" in value or "#" in value):
            return None
    except ValueError:
        return None
    return host


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate registration hint key.")
    return result


@dataclass(frozen=True)
class ClinicRoute:
    region: str
    canonical_host: str
    login_hosts: frozenset[str]


@dataclass(frozen=True)
class RegistrationHintConfig:
    region: str
    origins: dict[str, str]
    clinics: dict[str, ClinicRoute]
    drcloudy_example_confirmed: bool


def get_registration_hint_config() -> RegistrationHintConfig | None:
    """Load an enabled, self-consistent set without logging its contents."""
    region = os.environ.get("REGISTRATION_HINT_REGION", "")
    if region not in REGION_LABELS:
        return None
    hosts = {
        key: _address_host(os.environ.get(f"REGISTRATION_HINT_{key.upper()}_ORIGIN"), bare_origin=True)
        for key in REGION_LABELS
    }
    site = _address_host(os.environ.get("SITE_BASE_URL"), bare_origin=True)
    if not site or hosts[region] != site or not all(hosts.values()) or hosts["ru"] == hosts["eu"]:
        return None
    try:
        raw = json.loads(os.environ.get("REGISTRATION_HINT_CLINICS", "{}"),
                         object_pairs_hook=_unique_pairs)
        if not isinstance(raw, dict):
            return None
        clinics = {}
        for key, entry in raw.items():
            if not DOMAIN_PATTERN.fullmatch(key) or not isinstance(entry, dict):
                return None
            canonical = _address_host(entry.get("canonical_origin"), bare_origin=True)
            login_values = entry.get("login_hosts", [])
            placement = entry.get("region")
            if not canonical or placement not in ("ru", "eu") or not isinstance(login_values, list):
                return None
            login_hosts = [_address_host(value) for value in login_values]
            if any(host is None for host in login_hosts):
                return None
            clinics[key] = ClinicRoute(placement, canonical, frozenset(login_hosts))
    except (ValueError, RecursionError):
        return None
    verified_drcloudy_example = (
        os.environ.get("REGISTRATION_HINT_DRCLOUDY_EXAMPLE_CONFIRMED") == "1"
        and any(
            host.endswith(".drcloudy.com") and strict_account_key_for_custom_host(host) == (key, False)
            for key, route in clinics.items() if route.region == "eu"
            for host in (*route.login_hosts, route.canonical_host)
        )
    )
    return RegistrationHintConfig(
        region, {key: f"https://{host}" for key, host in hosts.items()}, clinics,
        verified_drcloudy_example,
    )


def _public_account_key(host: str) -> str | None:
    for suffix in _PUBLIC_SUFFIXES:
        key, separator, zone = host.partition(".")
        if separator and zone == suffix and DOMAIN_PATTERN.fullmatch(key):
            return key
    return None


async def recommend_registration_region(config: RegistrationHintConfig, value: str) -> str | None:
    """Return a region only for an exact, currently confirmed clinic record."""
    host = _address_host(value)
    if host is None:
        return None
    public_key = _public_account_key(host)
    custom_key, ambiguous = strict_account_key_for_custom_host(host)
    if ambiguous or (public_key and custom_key and public_key != custom_key):
        return None
    key = public_key or custom_key
    route = config.clinics.get(key) if key else None
    if route is None or (host != route.canonical_host and host not in route.login_hosts):
        return None
    canonical = await host_resolver.confirm_registration_billing_origin(key)
    return route.region if canonical == f"https://{route.canonical_host}" else None
