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


# ---------------------------------------------------------------- routing
# Second-level suffixes where the registrable ("bare") domain has three labels.
_TWO_LEVEL_SUFFIXES = frozenset({
    "co.in", "net.in", "org.in", "firm.in", "gen.in", "ind.in", "ac.in", "edu.in", "res.in",
    "co.uk", "org.uk", "com.au", "net.au", "co.nz", "com.sg", "com.my", "co.za",
})  # fmt: skip


def is_apex(domain: str) -> bool:
    """yourbrand.com / yourbrand.co.in (needs an A record) vs shop.yourbrand.com (a CNAME)."""
    labels = domain.split(".")
    suffix_len = 2 if ".".join(labels[-2:]) in _TWO_LEVEL_SUFFIXES else 1
    return len(labels) <= suffix_len + 1


@dataclass
class DnsRecord:
    type: str  # TXT, CNAME or A
    name: str  # what to type in the registrar's "Host"/"Name" box (full name)
    value: str
    purpose: str


@dataclass
class RoutingCheck:
    ok: bool
    found: list[str] = field(default_factory=list)
    problem: str | None = None


def routing_records(domain: str, cname_target: str, ingress_ips: list[str]) -> list[DnsRecord]:
    if is_apex(domain):
        if not ingress_ips:
            return []
        return [DnsRecord("A", domain, ip, "Points your domain at your Ecommee store") for ip in ingress_ips]
    return [DnsRecord("CNAME", domain, cname_target, "Points your domain at your Ecommee store")]


async def lookup(name: str, rdtype: str) -> list[str]:
    """Records of one type at `name`; [] when there are none. Raises on resolver failure."""
    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = LOOKUP_TIMEOUT_SECONDS
    try:
        answer = await resolver.resolve(name, rdtype)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    return [rdata.to_text().rstrip(".").lower() for rdata in answer]


async def check_routing(domain: str, cname_target: str, ingress_ips: list[str]) -> RoutingCheck:
    """Does the domain reach the platform? A CNAME to our target, or our IP addresses."""
    try:
        cnames = [] if is_apex(domain) else await lookup(domain, "CNAME")
        if cname_target.lower() in cnames:
            return RoutingCheck(True, cnames)
        addresses = await lookup(domain, "A")
        expected = set(ingress_ips) or set(await lookup(cname_target, "A"))
    except (dns.exception.Timeout, dns.resolver.NoNameservers):
        return RoutingCheck(False, problem="DNS did not answer. Try again in a few minutes.")
    except dns.exception.DNSException:
        return RoutingCheck(False, problem="The DNS lookup failed. Check the domain name.")
    if addresses and expected and set(addresses) <= expected:
        return RoutingCheck(True, cnames + addresses)
    if not cnames and not addresses:
        return RoutingCheck(False, problem="The domain does not point anywhere yet. DNS changes can take up to 48 hours.")
    return RoutingCheck(False, cnames + addresses, "The domain points somewhere else. Replace that record with the one shown.")


async def certificate_ready(domain: str) -> bool:
    """Whether the domain already answers HTTPS with a valid certificate.

    Only called after check_routing passed, so the connection goes to the
    platform's own ingress, never to a host the brand chose.
    """
    import asyncio
    import ssl

    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(domain, 443, ssl=ssl.create_default_context(), server_hostname=domain),
            timeout=LOOKUP_TIMEOUT_SECONDS,
        )
    except (OSError, asyncio.TimeoutError, ssl.SSLError):
        return False
    writer.close()
    return True
