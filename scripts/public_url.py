"""Opens a listing URL only when it is on the public internet. Used by metadata-audit.py --check-urls and by
delivery/pages.py for pages-check.

A listing URL is text someone wrote into a file, and the check runs on the person's machine. An address that only that
machine or its network can reach (localhost, a private address, a cloud metadata address) is refused before anything is
sent, and so is a redirect to one: the stores' reviewers could not open it either.

What this does not cover: a name is looked up here and once more by the connection, so a DNS server that changes its
answer in between is not caught. Behind an HTTP proxy the proxy looks the name up; a name this machine cannot resolve is
then left to it."""

import ipaddress
import socket
import urllib.request
from urllib.parse import urlsplit

LOCAL_NAMES = ("localhost", "local", "internal", "intranet", "lan", "home.arpa")
# A VPN tool that answers DNS itself gives every public name an address of this range (RFC 2544, never a real host).
STAND_IN = ipaddress.ip_network("198.18.0.0/15")
NAT64 = ipaddress.ip_network("64:ff9b::/96")


class NotPublic(ValueError):
    """The URL, or a page it redirects to, is not on the public internet. Nothing was sent to it."""


def _public(address):
    if address.version == 6:
        inner = address.ipv4_mapped or (ipaddress.ip_address(int(address) & 0xFFFFFFFF) if address in NAT64 else None)
        if inner:
            return _public(inner)
    return address.is_global and not address.is_multicast


def _literal(host):
    """The address a host is written as, or None for a name. 127.1, 0x7f000001 and 2130706433 are addresses too."""
    try:
        return ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        pass
    if host.rsplit(".", 1)[-1][:1].isdigit():
        try:
            return ipaddress.ip_address(socket.inet_aton(host))
        except OSError:
            pass
    return None


def is_public(url, resolve=socket.getaddrinfo):
    """False when the URL's host is this machine, a private network or a reserved address. Sends nothing to the host."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").rstrip(".").lower()
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not host:
        return False
    literal = _literal(host)
    if literal is not None:
        return _public(literal)
    if "." not in host or any(host == name or host.endswith("." + name) for name in LOCAL_NAMES):
        return False
    try:
        found = resolve(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return True  # No address to refuse. Opening it fails, or a proxy looks it up.
    addresses = [ipaddress.ip_address(row[4][0].split("%", 1)[0]) for row in found]
    return all(_public(a) or (a.version == 4 and a in STAND_IN) for a in addresses)


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_public(newurl):
            raise NotPublic("the page redirects to an address that is not public")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_public(request, timeout=8):
    """urlopen for a public http(s) URL. Raises NotPublic, before connecting, for any other. The body is not read."""
    if not is_public(request.full_url):
        raise NotPublic("the address is not public")
    return urllib.request.build_opener(_PublicRedirects()).open(request, timeout=timeout)
