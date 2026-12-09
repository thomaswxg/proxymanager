from __future__ import annotations

import base64
import binascii
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse


@dataclass
class NodeDTO:
    name: str
    protocol: str
    server: str
    port: int
    secrets: dict[str, Any] = field(default_factory=dict)
    tls_enabled: bool = False
    sni: str | None = None
    transport: str = "tcp"
    network_options: dict[str, Any] = field(default_factory=dict)
    security_options: dict[str, Any] = field(default_factory=dict)
    raw_uri: str | None = None
    source_item_key: str = ""
    region: str | None = None

    def normalized_hash(self) -> str:
        # identity excludes name and credentials; includes protocol/server/port/transport/tls/sni
        identity = {
            "protocol": self.protocol.lower(),
            "server": self.server.strip().lower().strip("[]"),
            "port": int(self.port),
            "transport": (self.transport or "tcp").lower(),
            "tls": bool(self.tls_enabled),
            "sni": (self.sni or "").lower(),
            "path": str(self.network_options.get("path", "")),
            "host": str(self.network_options.get("host", "")).lower(),
            "serviceName": str(self.network_options.get("serviceName", "")),
            "security": str(self.security_options.get("security", "")),
        }
        blob = json.dumps(identity, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class ParseError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _b64decode(value: str) -> bytes:
    value = value.strip().replace("\n", "").replace("\r", "")
    value = value.replace("-", "+").replace("_", "/")
    padding = (-len(value)) % 4
    value += "=" * padding
    try:
        return base64.b64decode(value, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ParseError("INVALID_BASE64", "Base64 解码失败") from exc


def decode_subscription_text(text: str) -> str:
    """Decode subscription body if it is base64; otherwise return as-is."""
    stripped = text.strip()
    if "://" in stripped or "\nproxies:" in stripped or stripped.startswith("proxies:"):
        return stripped
    if not stripped:
        return stripped
    try:
        decoded = _b64decode(stripped).decode("utf-8", errors="replace").strip()
    except ParseError:
        return stripped
    if "://" in decoded or "proxies:" in decoded:
        return decoded
    return stripped


def _first(qs: dict[str, list[str]], *keys: str, default: str | None = None) -> str | None:
    for key in keys:
        if key in qs and qs[key]:
            return qs[key][0]
    return default


def _truthy(value: str | None) -> bool:
    return str(value).lower() in {"1", "true", "yes", "on"}


def parse_vless(uri: str) -> NodeDTO:
    parsed = urlparse(uri)
    if not parsed.hostname or not parsed.port:
        raise ParseError("INVALID_URI", "vless 缺少主机或端口")
    qs = parse_qs(parsed.query, keep_blank_values=True)
    security = _first(qs, "security", default="none") or "none"
    transport = (_first(qs, "type", default="tcp") or "tcp").lower()
    network_options: dict[str, Any] = {}
    for key in ("path", "host", "serviceName", "mode", "headerType"):
        val = _first(qs, key)
        if val:
            network_options[key] = val
    security_options: dict[str, Any] = {"security": security}
    for key in ("sni", "fp", "pbk", "sid", "alpn", "flow", "allowInsecure"):
        val = _first(qs, key)
        if val:
            security_options[key] = val
    uuid = unquote(parsed.username or "")
    if not uuid:
        raise ParseError("INVALID_URI", "vless 缺少 UUID")
    return NodeDTO(
        name=unquote(parsed.fragment) or f"{parsed.hostname}:{parsed.port}",
        protocol="vless",
        server=parsed.hostname,
        port=int(parsed.port),
        secrets={"uuid": uuid},
        tls_enabled=security in {"tls", "reality", "xtls"},
        sni=_first(qs, "sni"),
        transport=transport,
        network_options=network_options,
        security_options=security_options,
        raw_uri=uri,
    )


def parse_vmess(uri: str) -> NodeDTO:
    payload = uri[len("vmess://"):].strip()
    try:
        data = json.loads(_b64decode(payload).decode("utf-8"))
    except (ParseError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ParseError("INVALID_VMESS", "vmess base64 JSON 无法解析") from exc
    if not isinstance(data, dict):
        raise ParseError("INVALID_VMESS", "vmess 内容不是 JSON 对象")
    server = str(data.get("add") or data.get("server") or "").strip()
    try:
        port = int(data.get("port") or 0)
    except (TypeError, ValueError) as exc:
        raise ParseError("INVALID_VMESS", "vmess 端口无效") from exc
    if not server or not (0 < port <= 65535):
        raise ParseError("INVALID_VMESS", "vmess 缺少服务器或端口")
    transport = str(data.get("net") or "tcp").lower()
    tls = str(data.get("tls") or "").lower() in {"tls", "reality", "xtls"}
    network_options: dict[str, Any] = {}
    for key in ("path", "host"):
        if data.get(key):
            network_options[key] = str(data[key])
    security_options: dict[str, Any] = {"security": str(data.get("tls") or "none")}
    if data.get("sni"):
        security_options["sni"] = str(data["sni"])
    if data.get("alpn"):
        security_options["alpn"] = str(data["alpn"])
    if data.get("fp"):
        security_options["fp"] = str(data["fp"])
    return NodeDTO(
        name=str(data.get("ps") or f"{server}:{port}"),
        protocol="vmess",
        server=server,
        port=port,
        secrets={"uuid": str(data.get("id") or ""), "alterId": data.get("aid", 0), "cipher": data.get("scy", "auto")},
        tls_enabled=tls,
        sni=str(data.get("sni") or "") or None,
        transport=transport,
        network_options=network_options,
        security_options=security_options,
        raw_uri=uri,
    )


def parse_trojan(uri: str) -> NodeDTO:
    parsed = urlparse(uri)
    if not parsed.hostname or not parsed.port:
        raise ParseError("INVALID_URI", "trojan 缺少主机或端口")
    password = unquote(parsed.username or "")
    if not password:
        raise ParseError("INVALID_URI", "trojan 缺少密码")
    qs = parse_qs(parsed.query, keep_blank_values=True)
    transport = (_first(qs, "type", default="tcp") or "tcp").lower()
    network_options: dict[str, Any] = {}
    for key in ("path", "host", "serviceName"):
        val = _first(qs, key)
        if val:
            network_options[key] = val
    security_options: dict[str, Any] = {"security": "tls"}
    for key in ("sni", "alpn", "fp", "allowInsecure"):
        val = _first(qs, key)
        if val:
            security_options[key] = val
    return NodeDTO(
        name=unquote(parsed.fragment) or f"{parsed.hostname}:{parsed.port}",
        protocol="trojan",
        server=parsed.hostname,
        port=int(parsed.port),
        secrets={"password": password},
        tls_enabled=True,
        sni=_first(qs, "sni", "peer") or parsed.hostname,
        transport=transport,
        network_options=network_options,
        security_options=security_options,
        raw_uri=uri,
    )


def parse_ss(uri: str) -> NodeDTO:
    body = uri[len("ss://"):]
    fragment = ""
    if "#" in body:
        body, fragment = body.split("#", 1)
        fragment = unquote(fragment)
    query = ""
    if "?" in body:
        body, query = body.split("?", 1)
    qs = parse_qs(query, keep_blank_values=True)

    method = password = server = None
    port = None
    if "@" in body:
        userinfo, hostpart = body.rsplit("@", 1)
        if ":" in userinfo and "=" not in userinfo:
            decoded_userinfo = unquote(userinfo)
        else:
            decoded_userinfo = _b64decode(unquote(userinfo)).decode("utf-8", errors="replace")
        if ":" not in decoded_userinfo:
            raise ParseError("INVALID_SS", "ss 用户信息无效")
        method, password = decoded_userinfo.split(":", 1)
        hp = hostpart
    else:
        decoded = _b64decode(body).decode("utf-8", errors="replace")
        if "@" not in decoded:
            raise ParseError("INVALID_SS", "ss 内容缺少 @")
        userinfo, hp = decoded.rsplit("@", 1)
        if ":" not in userinfo:
            raise ParseError("INVALID_SS", "ss 用户信息无效")
        method, password = userinfo.split(":", 1)

    hp = hp.split("/")[0]
    if hp.startswith("["):
        host, _, port_str = hp.rpartition(":")
        server = host.strip("[]")
        port = int(port_str)
    else:
        if ":" not in hp:
            raise ParseError("INVALID_SS", "ss 缺少端口")
        server, port_str = hp.rsplit(":", 1)
        port = int(port_str)
    if not server or not (0 < port <= 65535):
        raise ParseError("INVALID_SS", "ss 服务器或端口无效")

    network_options: dict[str, Any] = {}
    plugin = _first(qs, "plugin")
    if plugin:
        network_options["plugin"] = plugin
    return NodeDTO(
        name=fragment or f"{server}:{port}",
        protocol="ss",
        server=server,
        port=port,
        secrets={"method": method, "password": password},
        tls_enabled=False,
        transport="tcp",
        network_options=network_options,
        security_options={"security": "none"},
        raw_uri=uri,
    )


def parse_hysteria2(uri: str) -> NodeDTO:
    parsed = urlparse(uri)
    if not parsed.hostname or not parsed.port:
        raise ParseError("INVALID_URI", "hysteria2 缺少主机或端口")
    qs = parse_qs(parsed.query, keep_blank_values=True)
    password = unquote(parsed.username or "")
    if parsed.password:
        password = f"{password}:{unquote(parsed.password)}"
    if not password:
        raise ParseError("INVALID_URI", "hysteria2 缺少密码")
    security_options: dict[str, Any] = {"security": "tls"}
    for key in ("sni", "insecure", "obfs", "obfs-password", "alpn"):
        val = _first(qs, key)
        if val:
            security_options[key] = val
    return NodeDTO(
        name=unquote(parsed.fragment) or f"{parsed.hostname}:{parsed.port}",
        protocol="hysteria2",
        server=parsed.hostname,
        port=int(parsed.port),
        secrets={"password": password},
        tls_enabled=True,
        sni=_first(qs, "sni") or parsed.hostname,
        transport="udp",
        security_options=security_options,
        raw_uri=uri,
    )


def parse_uri(uri: str) -> NodeDTO:
    scheme = uri.split("://", 1)[0].lower() if "://" in uri else ""
    parsers = {
        "vless": parse_vless,
        "vmess": parse_vmess,
        "trojan": parse_trojan,
        "ss": parse_ss,
        "hysteria2": parse_hysteria2,
        "hy2": parse_hysteria2,
    }
    if scheme not in parsers:
        raise ParseError("UNSUPPORTED_PROTOCOL", f"暂不支持协议: {scheme or 'unknown'}")
    node = parsers[scheme](uri.strip())
    node.source_item_key = hashlib.sha256(node.normalized_hash().encode()).hexdigest()[:24]
    return node


def parse_clash_yaml(text: str) -> list[NodeDTO]:
    import yaml

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ParseError("INVALID_YAML", f"YAML 解析失败: {exc}") from exc
    if not isinstance(data, dict):
        raise ParseError("INVALID_YAML", "YAML 根节点不是对象")
    proxies = data.get("proxies")
    if not isinstance(proxies, list):
        raise ParseError("INVALID_YAML", "缺少 proxies 列表")
    nodes: list[NodeDTO] = []
    for proxy in proxies:
        if not isinstance(proxy, dict):
            continue
        protocol = str(proxy.get("type", "")).lower()
        if protocol not in {"vless", "vmess", "trojan", "ss", "hysteria2"}:
            continue
        server = str(proxy.get("server", ""))
        try:
            port = int(proxy.get("port", 0))
        except (TypeError, ValueError):
            continue
        if not server or not (0 < port <= 65535):
            continue
        transport = str(proxy.get("network", "tcp")).lower()
        network_options = {}
        for key in ("path", "host", "servername"):
            if proxy.get(key):
                network_options[key] = str(proxy[key])
        if proxy.get("ws-opts") and isinstance(proxy["ws-opts"], dict):
            ws = proxy["ws-opts"]
            if ws.get("path"):
                network_options["path"] = str(ws["path"])
            if isinstance(ws.get("headers"), dict) and ws["headers"].get("Host"):
                network_options["host"] = str(ws["headers"]["Host"])
        security_options = {"security": str(proxy.get("tls") and "tls" or "none")}
        if proxy.get("sni"):
            security_options["sni"] = str(proxy["sni"])
        if proxy.get("skip-cert-verify") is not None:
            security_options["allowInsecure"] = str(proxy["skip-cert-verify"]).lower()
        secrets: dict[str, Any] = {}
        if protocol == "vless":
            secrets["uuid"] = str(proxy.get("uuid", ""))
            if proxy.get("flow"):
                security_options["flow"] = str(proxy["flow"])
            if proxy.get("reality-opts") and isinstance(proxy["reality-opts"], dict):
                security_options["security"] = "reality"
                ro = proxy["reality-opts"]
                if ro.get("public-key"):
                    security_options["pbk"] = str(ro["public-key"])
                if ro.get("short-id"):
                    security_options["sid"] = str(ro["short-id"])
        elif protocol == "vmess":
            secrets["uuid"] = str(proxy.get("uuid", ""))
            secrets["alterId"] = proxy.get("alterId", 0)
            secrets["cipher"] = proxy.get("cipher", "auto")
        elif protocol == "trojan":
            secrets["password"] = str(proxy.get("password", ""))
        elif protocol == "ss":
            secrets["method"] = str(proxy.get("cipher", ""))
            secrets["password"] = str(proxy.get("password", ""))
        elif protocol == "hysteria2":
            secrets["password"] = str(proxy.get("password", ""))
        nodes.append(
            NodeDTO(
                name=str(proxy.get("name", f"{server}:{port}")),
                protocol=protocol,
                server=server,
                port=port,
                secrets=secrets,
                tls_enabled=bool(proxy.get("tls")) or protocol in {"trojan", "hysteria2"},
                sni=str(proxy.get("sni") or proxy.get("servername") or "") or None,
                transport=transport,
                network_options=network_options,
                security_options=security_options,
            )
        )
    return nodes


def parse_subscription(text: str) -> tuple[list[NodeDTO], list[dict], str]:
    """Return nodes, errors, detected_format."""
    decoded = decode_subscription_text(text)
    stripped = decoded.strip()
    errors: list[dict] = []
    if stripped.startswith("proxies:") or "\nproxies:" in stripped:
        try:
            nodes = parse_clash_yaml(stripped)
            return nodes, errors, "clash_yaml"
        except ParseError as exc:
            return [], [{"code": exc.code, "message": exc.message, "line": 0}], "clash_yaml"

    nodes: list[NodeDTO] = []
    lines = [line.strip() for line in stripped.splitlines() if line.strip()]
    for idx, line in enumerate(lines, start=1):
        if line.startswith("#") or "://" not in line:
            continue
        try:
            nodes.append(parse_uri(line))
        except ParseError as exc:
            errors.append({"code": exc.code, "message": exc.message, "line": idx, "preview": line[:80]})
        except Exception as exc:  # noqa: BLE001 - isolate single line failures
            errors.append({"code": "PARSE_ERROR", "message": str(exc)[:200], "line": idx, "preview": line[:80]})
    detected = "uri_list" if nodes else ("empty" if not errors else "unknown")
    return nodes, errors, detected
