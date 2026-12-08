"""Filesystem and network access policy for CSV Editor.

Tool arguments come from an LLM, which may be steered by untrusted data (prompt
injection inside a CSV, a web page, an email...). Every path the server reads or
writes, and every URL it fetches, is therefore checked against an operator-set policy:

* ``CSV_EDITOR_ALLOWED_DIRS`` -- directories the server may read from and write to,
  separated by ``os.pathsep`` (``;`` on Windows, ``:`` elsewhere). Defaults to the
  current working directory. Symlinks are resolved before the check.
* ``CSV_EDITOR_ALLOW_PRIVATE_URLS`` -- set to ``true`` to let ``load_csv_from_url``
  fetch loopback, private, link-local (cloud metadata) and other non-public addresses.
  Off by default to prevent SSRF.
"""

import ipaddress
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict


class SecuritySettings(BaseSettings):
    """Operator-controlled access policy (read from the environment)."""

    allowed_dirs: str = ""
    allow_private_urls: bool = False

    model_config = SettingsConfigDict(env_prefix="CSV_EDITOR_", case_sensitive=False)


class AccessDeniedError(ValueError):
    """Raised when a path or URL falls outside the configured policy."""


def get_security_settings() -> SecuritySettings:
    # Deliberately not cached: cheap to build, and env changes take effect immediately.
    return SecuritySettings()


def get_allowed_roots() -> list[Path]:
    raw = get_security_settings().allowed_dirs
    entries = [e.strip() for e in raw.split(os.pathsep) if e.strip()] if raw else []
    if not entries:
        entries = [str(Path.cwd())]
    return [Path(e).expanduser().resolve() for e in entries]


def resolve_allowed_path(file_path: str | os.PathLike) -> Path:
    """Resolve ``file_path`` and ensure it lies inside an allowed directory.

    Returns the resolved absolute path, or raises :class:`AccessDeniedError`.
    Relative paths are resolved against the current working directory.
    """
    if not str(file_path).strip():
        raise AccessDeniedError("Empty file path")
    resolved = Path(file_path).expanduser().resolve()
    roots = get_allowed_roots()
    if any(resolved == root or resolved.is_relative_to(root) for root in roots):
        return resolved
    allowed = os.pathsep.join(str(r) for r in roots)
    raise AccessDeniedError(
        f"Access denied: {resolved} is outside the allowed directories ({allowed}). "
        "Set CSV_EDITOR_ALLOWED_DIRS to permit other locations."
    )


def _is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def check_url_allowed(url: str) -> None:
    """Raise :class:`AccessDeniedError` if ``url`` targets a non-public address.

    Every address the hostname resolves to must be public. Note this check runs before
    the request, so it narrows but cannot fully close DNS-rebinding windows; operators
    exposing the server to untrusted networks should also egress-filter.
    """
    if get_security_settings().allow_private_urls:
        return
    host = urlparse(url).hostname
    if not host:
        raise AccessDeniedError("URL has no host")
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise AccessDeniedError(f"Could not resolve host {host!r}: {e}") from e
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        if not _is_public_ip(ip):
            raise AccessDeniedError(
                f"Access denied: {host} resolves to non-public address {ip}. "
                "Set CSV_EDITOR_ALLOW_PRIVATE_URLS=true to permit internal URLs."
            )
