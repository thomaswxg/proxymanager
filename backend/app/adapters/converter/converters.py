from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

from app.adapters.subscription.parsers import NodeDTO


@dataclass
class ConversionResult:
    content: str
    content_type: str
    warnings: list[str]
    skipped: list[dict]
    supported: list[str]


def _uri_for(node: NodeDTO) -> str | None:
    if node.protocol == "vless":
        uuid = node.secrets.get("uuid", "")
        params: dict[str, Any] = {"type": node.transport, "security": node.security_options.get("security", "none")}
        for key in ("sni", "fp", "pbk", "sid", "alpn", "flow", "allowInsecure"):
            if node.security_options.get(key):
                params[key] = node.security_options[key]
        for key in ("path", "host", "serviceName", "mode"):
            if node.network_options.get(key):
                params[key] = node.network_options[key]
        return f"vless://{quote(uuid)}@{node.server}:{node.port}?{urlencode(params)}#{quote(node.name)}"
    if node.protocol == "vmess":
        obj = {
            "v": "2",
            "ps": node.name,
            "add": node.server,
            "port": str(node.port),
            "id": node.secrets.get("uuid", ""),
            "aid": str(node.secrets.get("alterId", 0)),
            "scy": node.secrets.get("cipher", "auto"),
            "net": node.transport,
            "type": "none",
            "host": node.network_options.get("host", ""),
            "path": node.network_options.get("path", ""),
            "tls": "tls" if node.tls_enabled else "",
            "sni": node.sni or "",
        }
        raw = base64.b64encode(json.dumps(obj, ensure_ascii=False).encode("utf-8")).decode("ascii")
        return f"vmess://{raw}"
    if node.protocol == "trojan":
        params = {"type": node.transport}
        for key in ("sni", "alpn", "fp"):
            if node.security_options.get(key):
                params[key] = node.security_options[key]
        for key in ("path", "host", "serviceName"):
            if node.network_options.get(key):
                params[key] = node.network_options[key]
        return f"trojan://{quote(str(node.secrets.get('password', '')))}@{node.server}:{node.port}?{urlencode(params)}#{quote(node.name)}"
    if node.protocol == "ss":
        userinfo = base64.urlsafe_b64encode(
            f"{node.secrets.get('method', '')}:{node.secrets.get('password', '')}".encode()
        ).decode().rstrip("=")
        return f"ss://{userinfo}@{node.server}:{node.port}#{quote(node.name)}"
    if node.protocol == "hysteria2":
        params = {}
        for key in ("sni", "insecure", "obfs", "obfs-password"):
            if node.security_options.get(key):
                params[key] = node.security_options[key]
        query = f"?{urlencode(params)}" if params else ""
        return f"hysteria2://{quote(str(node.secrets.get('password', '')))}@{node.server}:{node.port}{query}#{quote(node.name)}"
    return None


def convert_base64_uri(nodes: list[NodeDTO], *, options: dict | None = None) -> ConversionResult:
    lines: list[str] = []
    skipped: list[dict] = []
    warnings: list[str] = []
    for node in nodes:
        uri = _uri_for(node)
        if not uri:
            skipped.append({"name": node.name, "reason": "UNSUPPORTED_PROTOCOL", "protocol": node.protocol})
            continue
        lines.append(uri)
    raw = "\n".join(lines)
    content = base64.b64encode(raw.encode("utf-8")).decode("ascii")
    return ConversionResult(
        content=content,
        content_type="text/plain; charset=utf-8",
        warnings=warnings,
        skipped=skipped,
        supported=["vless", "vmess", "trojan", "ss", "hysteria2"],
    )


def _clash_proxy(node: NodeDTO) -> dict | None:
    base = {"name": node.name, "server": node.server, "port": node.port}
    if node.protocol == "vless":
        proxy = {
            **base,
            "type": "vless",
            "uuid": node.secrets.get("uuid", ""),
            "network": node.transport,
            "tls": node.tls_enabled,
            "udp": True,
        }
        if node.sni:
            proxy["servername"] = node.sni
        if node.security_options.get("security") == "reality":
            proxy["reality-opts"] = {
                "public-key": node.security_options.get("pbk", ""),
                "short-id": node.security_options.get("sid", ""),
            }
            proxy["client-fingerprint"] = node.security_options.get("fp", "chrome")
        if node.security_options.get("flow"):
            proxy["flow"] = node.security_options["flow"]
    elif node.protocol == "vmess":
        proxy = {
            **base,
            "type": "vmess",
            "uuid": node.secrets.get("uuid", ""),
            "alterId": int(node.secrets.get("alterId", 0) or 0),
            "cipher": node.secrets.get("cipher", "auto"),
            "network": node.transport,
            "tls": node.tls_enabled,
            "udp": True,
        }
    elif node.protocol == "trojan":
        proxy = {
            **base,
            "type": "trojan",
            "password": node.secrets.get("password", ""),
            "network": node.transport,
            "sni": node.sni or node.server,
            "udp": True,
            "skip-cert-verify": False,
        }
    elif node.protocol == "ss":
        proxy = {
            **base,
            "type": "ss",
            "cipher": node.secrets.get("method", ""),
            "password": node.secrets.get("password", ""),
            "udp": True,
        }
    elif node.protocol == "hysteria2":
        proxy = {
            **base,
            "type": "hysteria2",
            "password": node.secrets.get("password", ""),
            "sni": node.sni or node.server,
            "skip-cert-verify": str(node.security_options.get("insecure", "false")).lower() == "true",
        }
    else:
        return None
    if node.transport == "ws":
        proxy["ws-opts"] = {"path": node.network_options.get("path", "/")}
        if node.network_options.get("host"):
            proxy["ws-opts"]["headers"] = {"Host": node.network_options["host"]}
    elif node.transport == "grpc":
        proxy["grpc-opts"] = {"grpc-service-name": node.network_options.get("serviceName", "")}
    return proxy


def convert_clash(nodes: list[NodeDTO], *, options: dict | None = None) -> ConversionResult:
    import yaml

    proxies: list[dict] = []
    skipped: list[dict] = []
    warnings: list[str] = []
    seen_names: set[str] = set()
    for node in nodes:
        proxy = _clash_proxy(node)
        if not proxy:
            skipped.append({"name": node.name, "reason": "UNSUPPORTED_PROTOCOL", "protocol": node.protocol})
            continue
        name = proxy["name"]
        suffix = 2
        while name in seen_names:
            name = f"{proxy['name']} ({suffix})"
            suffix += 1
            warnings.append(f"节点名称冲突已重命名: {proxy['name']} -> {name}")
        proxy["name"] = name
        seen_names.add(name)
        proxies.append(proxy)
    proxy_names = [p["name"] for p in proxies]
    data = {
        "mixed-port": 7890,
        "allow-lan": False,
        "mode": "rule",
        "log-level": "info",
        "proxies": proxies,
        "proxy-groups": [
            {"name": "PROXY", "type": "select", "proxies": list(proxy_names) or ["DIRECT"]},
            {"name": "AUTO", "type": "url-test", "proxies": list(proxy_names) or ["DIRECT"], "url": "http://www.gstatic.com/generate_204", "interval": 300},
        ],
        "rules": ["MATCH,PROXY"],
    }
    return ConversionResult(
        content=yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        content_type="text/yaml; charset=utf-8",
        warnings=warnings,
        skipped=skipped,
        supported=["vless", "vmess", "trojan", "ss", "hysteria2"],
    )


def _singbox_outbound(node: NodeDTO) -> dict | None:
    if node.protocol == "vless":
        out = {
            "type": "vless",
            "tag": node.name,
            "server": node.server,
            "server_port": node.port,
            "uuid": node.secrets.get("uuid", ""),
        }
        if node.security_options.get("flow"):
            out["flow"] = node.security_options["flow"]
    elif node.protocol == "vmess":
        out = {
            "type": "vmess",
            "tag": node.name,
            "server": node.server,
            "server_port": node.port,
            "uuid": node.secrets.get("uuid", ""),
            "security": node.secrets.get("cipher", "auto"),
            "alter_id": int(node.secrets.get("alterId", 0) or 0),
        }
    elif node.protocol == "trojan":
        out = {
            "type": "trojan",
            "tag": node.name,
            "server": node.server,
            "server_port": node.port,
            "password": node.secrets.get("password", ""),
        }
    elif node.protocol == "ss":
        out = {
            "type": "shadowsocks",
            "tag": node.name,
            "server": node.server,
            "server_port": node.port,
            "method": node.secrets.get("method", ""),
            "password": node.secrets.get("password", ""),
        }
    elif node.protocol == "hysteria2":
        out = {
            "type": "hysteria2",
            "tag": node.name,
            "server": node.server,
            "server_port": node.port,
            "password": node.secrets.get("password", ""),
        }
    else:
        return None
    if node.tls_enabled:
        tls: dict[str, Any] = {"enabled": True}
        if node.sni:
            tls["server_name"] = node.sni
        if str(node.security_options.get("allowInsecure", "false")).lower() in {"1", "true", "yes"}:
            tls["insecure"] = True
        if node.security_options.get("alpn"):
            tls["alpn"] = str(node.security_options["alpn"]).split(",")
        if node.security_options.get("security") == "reality":
            tls["reality"] = {
                "enabled": True,
                "public_key": node.security_options.get("pbk", ""),
                "short_id": node.security_options.get("sid", ""),
            }
        out["tls"] = tls
    if node.transport == "ws":
        out["transport"] = {"type": "ws", "path": node.network_options.get("path", "/")}
        if node.network_options.get("host"):
            out["transport"]["headers"] = {"Host": node.network_options["host"]}
    elif node.transport == "grpc":
        out["transport"] = {"type": "grpc", "service_name": node.network_options.get("serviceName", "")}
    return out


def convert_singbox(nodes: list[NodeDTO], *, options: dict | None = None) -> ConversionResult:
    outbounds: list[dict] = []
    skipped: list[dict] = []
    for node in nodes:
        out = _singbox_outbound(node)
        if not out:
            skipped.append({"name": node.name, "reason": "UNSUPPORTED_PROTOCOL", "protocol": node.protocol})
            continue
        outbounds.append(out)
    tags = [o["tag"] for o in outbounds]
    data = {
        "log": {"level": "info"},
        "inbounds": [{"type": "mixed", "tag": "mixed-in", "listen": "127.0.0.1", "listen_port": 2080}],
        "outbounds": [
            *outbounds,
            {"type": "selector", "tag": "proxy", "outbounds": tags or ["direct"]},
            {"type": "direct", "tag": "direct"},
        ],
        "route": {"final": "proxy"},
    }
    return ConversionResult(
        content=json.dumps(data, ensure_ascii=False, indent=2),
        content_type="application/json; charset=utf-8",
        warnings=[],
        skipped=skipped,
        supported=["vless", "vmess", "trojan", "ss", "hysteria2"],
    )


CONVERTERS = {
    "base64": convert_base64_uri,
    "uri": convert_base64_uri,
    "clash": convert_clash,
    "mihomo": convert_clash,
    "singbox": convert_singbox,
    "sing-box": convert_singbox,
}


def convert(nodes: list[NodeDTO], fmt: str, options: dict | None = None) -> ConversionResult:
    key = (fmt or "base64").lower()
    if key not in CONVERTERS:
        raise ValueError(f"暂不支持的目标格式: {fmt}")
    return CONVERTERS[key](nodes, options=options or {})

