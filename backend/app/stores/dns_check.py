"""Prove a brand controls a custom domain: the TXT record at
`_ecomme-verify.<domain>` must contain `ecomme-verify=<token>`.

Records made before the platform was renamed (CliQ -> Ecomme) still count:
`_cliq-verify.<domain>` holding `cliq-verify=<token>` (or the new value).

Only a DNS query is made (no HTTP request to the domain), so this cannot be
used to reach internal services. Lookups time out quickly and a failure is
reported, never treated as success.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import dns.asyncresolver
import dns.exception
import dns.resolver

VERIFY_PREFIX = "_ecomme-verify"
VERIFY_VALUE_PREFIX = "ecomme-verify="
LEGACY_VERIFY_PREFIX = "_cliq-verify"
LEGACY_VERIFY_VALUE_PREFIX = "cliq-verify="
LOOKUP_TIMEOUT_SECONDS = 5.0


@dataclass
class DnsCheck:
    verified: bool
    record_name: str
    expected: str
    found: list[str] = field(default_factory=list)
    problem: str | None = None


async def lookup_txt(name: str) -> list[str]:
    """TXT strings at `name`; [] when there are none. Raises on resolver failure."""
    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = LOOKUP_TIMEOUT_SECONDS
    try:
        answer = await resolver.resolve(name, "TXT")
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    return [b"".join(rdata.strings).decode("utf-8", "replace") for rdata in answer]


def record_name(domain: str) -> str:
    return f"{VERIFY_PREFIX}.{domain}"


def record_value(token: str) -> str:
    return f"{VERIFY_VALUE_PREFIX}{token}"


async def check_ownership(domain: str, token: str | None) -> DnsCheck:
    name = record_name(domain)
    expected = record_value(token) if token else ""
    if not token:
        return DnsCheck(False, name, expected, problem="This domain has no verification token.")
    try:
        found = await lookup_txt(name)
        if expected not in (value.strip() for value in found):
            # A record added under the platform's old name still proves ownership.
            legacy = await lookup_txt(f"{LEGACY_VERIFY_PREFIX}.{domain}")
            if {expected, f"{LEGACY_VERIFY_VALUE_PREFIX}{token}"} & {value.strip() for value in legacy}:
                return DnsCheck(True, name, expected, found + legacy)
    except (dns.exception.Timeout, dns.resolver.NoNameservers):
        return DnsCheck(False, name, expected, problem="DNS did not answer. Try again in a few minutes.")
    except dns.exception.DNSException:
        return DnsCheck(False, name, expected, problem="The DNS lookup failed. Check the domain name.")
    if expected in (value.strip() for value in found):
        return DnsCheck(True, name, expected, found)
    problem = (
        "The TXT record was not found yet. DNS changes can take up to 48 hours."
        if not found
        else "A TXT record exists but does not contain the expected value."
    )
    return DnsCheck(False, name, expected, found, problem)
