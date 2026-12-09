from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx

from app.core.config import settings


class FetchError(Exception):
    def __init__(self, code: str, message: str, http_status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


@dataclass
class FetchResult:
    text: str
    status_code: int
    final_url: str
    content_type: str


BLOCKED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("::/128"),
]

BLOCKED_HOSTNAMES = {"localhost", "metadata.google.internal", "metadata", "instance-data"}


def _is_public_ip(ip: ipaddress._BaseAddress) -> bool:
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return False
    return not any(ip in net for net in BLOCKED_NETWORKS)


def validate_url(url: str, *, allow_private: bool = False) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise FetchError("URL_SCHEME_FORBIDDEN", "只允许 http/https 地址")
    if not parsed.hostname:
        raise FetchError("URL_INVALID", "地址缺少主机名")
    if parsed.username or parsed.password:
        raise FetchError("URL_INVALID", "订阅地址不允许包含认证信息")
    host = parsed.hostname.lower().strip("[]")
    if allow_private:
        return
    if host in BLOCKED_HOSTNAMES:
        raise FetchError("SSRF_BLOCKED", "禁止访问本机或元数据地址")
    try:
        ip = ipaddress.ip_address(host)
        if not _is_public_ip(ip):
            raise FetchError("SSRF_BLOCKED", "禁止访问私网、环回或保留地址")
        return
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise FetchError("DNS_RESOLUTION_FAILED", f"域名解析失败: {host}") from exc
    resolved = {info[4][0] for info in infos}
    if not resolved:
        raise FetchError("DNS_RESOLUTION_FAILED", f"域名无解析结果: {host}")
    for addr in resolved:
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if not _is_public_ip(ip):
            raise FetchError("SSRF_BLOCKED", f"域名解析到受限地址: {addr}")


def validate_panel_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise FetchError("URL_SCHEME_FORBIDDEN", "面板地址只允许 http/https")
    if not parsed.hostname:
        raise FetchError("URL_INVALID", "面板地址缺少主机名")


async def fetch_subscription(url: str, *, allow_private: bool | None = None) -> FetchResult:
    allow_private = settings.fetch_allow_private_hosts if allow_private is None else allow_private
    current = url
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(settings.fetch_timeout_seconds),
        follow_redirects=False,
        headers={"User-Agent": "ProxyManager/0.1 (+subscription-fetcher)"},
    ) as client:
        for _ in range(settings.fetch_max_redirects + 1):
            validate_url(current, allow_private=allow_private)
            try:
                async with client.stream("GET", current) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise FetchError("REDIRECT_INVALID", "重定向缺少 Location", response.status_code)
                        current = urljoin(current, location)
                        continue
                    if response.status_code >= 400:
                        raise FetchError("SOURCE_HTTP_ERROR", f"订阅源返回 HTTP {response.status_code}", response.status_code)
                    content_type = response.headers.get("content-type", "").lower()
                    if content_type and not any(
                        t in content_type for t in ("text/", "application/octet-stream", "application/json", "application/x-yaml", "yaml")
                    ):
                        raise FetchError("CONTENT_TYPE_REJECTED", f"不支持的响应类型: {content_type}", response.status_code)
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > settings.fetch_max_bytes:
                            raise FetchError("SOURCE_TOO_LARGE", "订阅内容超过大小限制", response.status_code)
                        chunks.append(chunk)
                    body = b"".join(chunks)
                    return FetchResult(
                        text=body.decode("utf-8", errors="replace"),
                        status_code=response.status_code,
                        final_url=str(response.url),
                        content_type=content_type,
                    )
            except httpx.TimeoutException as exc:
                raise FetchError("SOURCE_FETCH_TIMEOUT", "订阅源请求超时") from exc
            except httpx.HTTPError as exc:
                raise FetchError("SOURCE_FETCH_FAILED", f"订阅源请求失败: {exc.__class__.__name__}") from exc
        raise FetchError("TOO_MANY_REDIRECTS", "重定向次数超过限制")
