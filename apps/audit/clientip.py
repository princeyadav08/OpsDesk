"""
Which address a request really came from.

Without a proxy in front of OpsDesk the answer is REMOTE_ADDR: the address of the connection itself.
Behind Nginx (or another proxy) REMOTE_ADDR is the proxy, and the visitor's address is in the X-Forwarded-For header.
A client can write anything in that header, so it is believed only when the connection comes from a proxy that the
owner listed in OPSDESK_TRUSTED_PROXIES, and then only the part that trusted proxies added: the list is read from the
right, trusted proxies are skipped, and the first address that is not a trusted proxy is the visitor. Anything the
visitor wrote at the left end of the list is never reached.

This file needs no Django, so it can be tested on its own.
"""

import ipaddress


def parse_address(value):
    """An ipaddress object, or None if `value` is not an IP address. An IPv4 address written in IPv6 form becomes plain IPv4."""
    try:
        address = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return None
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address


def is_trusted(address, networks):
    return any(address in network for network in networks)


def resolve_client_ip(remote_addr, forwarded_for, trusted_networks):
    """The visitor's address as text, or None when even REMOTE_ADDR is not an address."""
    remote = parse_address(remote_addr)
    if remote is None:
        return None
    if not trusted_networks or not forwarded_for or not is_trusted(remote, trusted_networks):
        return str(remote)
    for part in reversed(forwarded_for.split(",")):
        if not part.strip():
            continue
        address = parse_address(part)
        if address is None:
            return str(remote)  # something that is not an address: believe nothing in this header
        if not is_trusted(address, trusted_networks):
            return str(address)
    return str(remote)  # every address in the list is a trusted proxy
