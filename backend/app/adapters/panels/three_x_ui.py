from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.security import decrypt_secret


@dataclass
class PanelCredentials:
    base_url: str
    auth_mode: str = "bearer_token"
    credential: str = ""
    tls_verify: bool = True
    timeout: float = 15.0


@dataclass
class PanelHealth:
    dns_ok: bool
    tls_ok: bool
    auth_ok: bool
    version: str | None = None
    error: str | None = None


@dataclass
class InboundDTO:
    remote_id: str
    protocol: str
    port: int
    remark: str
    raw: dict[str, Any] = field(default_factory=dict)
    clients: list[dict[str, Any]] = field(default_factory=list)


class ThreeXUIAdapter:
    """Read-only 3X-UI adapter. API paths may differ by panel version; capability matrix is recorded."""

    def __init__(self, creds: PanelCredentials):
        self.creds = creds
        self.base = creds.base_url.rstrip("/")
        self._client = httpx.Client(
            timeout=httpx.Timeout(creds.timeout),
            verify=creds.tls_verify,
            follow_redirects=True,
            headers={"Accept": "application/json"},
        )

    def _auth_headers(self) -> dict[str, str]:
        if self.creds.auth_mode == "bearer_token":
            return {"Authorization": f"Bearer {self.creds.credential}"}
        return {}

    def login(self) -> None:
        if self.creds.auth_mode != "session_cookie":
            return
        payload = json.loads(self.creds.credential or "{}")
        resp = self._client.post(
            f"{self.base}/login",
            data={"username": payload.get("username", ""), "password": payload.get("password", "")},
        )
        if resp.status_code >= 400:
            raise PermissionError(f"3X-UI 登录失败: HTTP {resp.status_code}")

    def health_check(self) -> PanelHealth:
        dns_ok = tls_ok = auth_ok = False
        version = None
        try:
            resp = self._client.get(f"{self.base}/panel/api/inbounds/list", headers=self._auth_headers())
            dns_ok = True
            tls_ok = resp.status_code is not None
            if resp.status_code == 401 or resp.status_code == 403:
                return PanelHealth(dns_ok=True, tls_ok=True, auth_ok=False, error="认证失败")
            if resp.status_code >= 400:
                return PanelHealth(dns_ok=True, tls_ok=True, auth_ok=False, error=f"HTTP {resp.status_code}")
            auth_ok = True
            body = self._safe_json(resp)
            version = str(body.get("version") or "")
            return PanelHealth(dns_ok=dns_ok, tls_ok=tls_ok, auth_ok=auth_ok, version=version or None)
        except httpx.ConnectError as exc:
            return PanelHealth(dns_ok=False, tls_ok=False, auth_ok=False, error=f"连接失败: {exc.__class__.__name__}")
        except httpx.TimeoutException:
            return PanelHealth(dns_ok=False, tls_ok=False, auth_ok=False, error="连接超时")
        except httpx.HTTPError as exc:
            return PanelHealth(dns_ok=dns_ok, tls_ok=tls_ok, auth_ok=False, error=str(exc)[:200])

    @staticmethod
    def _safe_json(resp: httpx.Response) -> dict:
        try:
            data = resp.json()
            return data if isinstance(data, dict) else {"data": data}
        except ValueError:
            return {"raw_text": resp.text[:500]}

    def list_inbounds(self) -> list[InboundDTO]:
        self.login()
        resp = self._client.get(f"{self.base}/panel/api/inbounds/list", headers=self._auth_headers())
        if resp.status_code >= 400:
            raise RuntimeError(f"读取入站失败: HTTP {resp.status_code}")
        data = self._safe_json(resp)
        obj = data.get("obj")
        if obj is None:
            obj = data.get("data") or []
        if isinstance(obj, dict):
            obj = obj.get("inbounds", [])
        if not isinstance(obj, list):
            raise RuntimeError("3X-UI 入站响应结构未知")
        result: list[InboundDTO] = []
        for item in obj:
            if not isinstance(item, dict):
                continue
            settings = item.get("settings")
            if isinstance(settings, str):
                try:
                    settings = json.loads(settings)
                except json.JSONDecodeError:
                    settings = {}
            clients = []
            if isinstance(settings, dict) and isinstance(settings.get("clients"), list):
                clients = [c for c in settings["clients"] if isinstance(c, dict)]
            result.append(
                InboundDTO(
                    remote_id=str(item.get("id", "")),
                    protocol=str(item.get("protocol", "")),
                    port=int(item.get("port") or 0),
                    remark=str(item.get("remark", "")),
                    raw=item,
                    clients=clients,
                )
            )
        return result

    def client_stats(self) -> dict[str, dict]:
        """Return client stats mapped by email/id when endpoint is available."""
        resp = self._client.get(f"{self.base}/panel/api/inbounds/clientIps", headers=self._auth_headers())
        if resp.status_code >= 400:
            return {}
        return self._safe_json(resp)

    def close(self) -> None:
        self._client.close()


def adapter_from_panel(panel) -> ThreeXUIAdapter:
    credential = decrypt_secret(panel.credential_ciphertext) or ""
    return ThreeXUIAdapter(
        PanelCredentials(
            base_url=panel.base_url,
            auth_mode=panel.auth_mode,
            credential=credential,
            tls_verify=panel.tls_verify,
            timeout=float(panel.timeout_seconds),
        )
    )
