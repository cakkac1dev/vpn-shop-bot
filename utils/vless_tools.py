"""Конвертация Xray client JSON конфигов в vless:// ссылки и сборка подписки.

Поддерживает:
- Один конфиг (объект) или массив конфигов
- VLESS + Reality / TLS / none
- Транспорт: tcp, grpc, ws, http/h2, quic
"""
from __future__ import annotations

import base64
import json
import urllib.parse
from typing import Any


def _find_proxy_outbound(cfg: dict[str, Any]) -> dict[str, Any] | None:
    """Найти outbound с протоколом vless (обычно tag=proxy)."""
    outbounds = cfg.get("outbounds") or []
    # Сначала ищем tag=proxy, потом первый vless
    for ob in outbounds:
        if ob.get("tag") == "proxy" and ob.get("protocol") == "vless":
            return ob
    for ob in outbounds:
        if ob.get("protocol") == "vless":
            return ob
    return None


def xray_config_to_vless(cfg: dict[str, Any]) -> str | None:
    """Преобразовать один Xray client config в vless:// ссылку. None если не VLESS."""
    ob = _find_proxy_outbound(cfg)
    if not ob:
        return None

    settings = ob.get("settings") or {}
    vnext = (settings.get("vnext") or [{}])[0]
    address = vnext.get("address")
    port = vnext.get("port")
    users = vnext.get("users") or [{}]
    user = users[0]
    uuid = user.get("id")
    if not (address and port and uuid):
        return None

    encryption = user.get("encryption") or "none"
    flow = user.get("flow") or ""

    stream = ob.get("streamSettings") or {}
    network = stream.get("network") or "tcp"
    security = stream.get("security") or "none"

    params: dict[str, str] = {
        "encryption": encryption,
        "security": security,
        "type": network,
    }
    if flow:
        params["flow"] = flow

    # Reality
    if security == "reality":
        rs = stream.get("realitySettings") or {}
        if rs.get("serverName"):
            params["sni"] = rs["serverName"]
        if rs.get("publicKey"):
            params["pbk"] = rs["publicKey"]
        if rs.get("shortId"):
            params["sid"] = rs["shortId"]
        if rs.get("fingerprint"):
            params["fp"] = rs["fingerprint"]
        if rs.get("spiderX"):
            params["spx"] = rs["spiderX"]
    # TLS
    elif security == "tls":
        ts = stream.get("tlsSettings") or {}
        if ts.get("serverName"):
            params["sni"] = ts["serverName"]
        if ts.get("fingerprint"):
            params["fp"] = ts["fingerprint"]
        alpn = ts.get("alpn")
        if alpn:
            params["alpn"] = ",".join(alpn) if isinstance(alpn, list) else str(alpn)

    # Транспорт
    if network == "grpc":
        gs = stream.get("grpcSettings") or {}
        if gs.get("serviceName"):
            params["serviceName"] = gs["serviceName"]
        # mode: false → gun (single), true → multi
        params["mode"] = "multi" if gs.get("mode") else "gun"
        if gs.get("authority"):
            params["authority"] = gs["authority"]
    elif network == "ws":
        ws = stream.get("wsSettings") or {}
        if ws.get("path"):
            params["path"] = ws["path"]
        host = (ws.get("headers") or {}).get("Host")
        if host:
            params["host"] = host
    elif network in ("http", "h2"):
        hs = stream.get("httpSettings") or {}
        if hs.get("path"):
            params["path"] = hs["path"]
        hosts = hs.get("host")
        if hosts:
            params["host"] = ",".join(hosts) if isinstance(hosts, list) else str(hosts)
    elif network == "tcp":
        tcp = stream.get("tcpSettings") or {}
        header = (tcp.get("header") or {})
        if header.get("type") == "http":
            params["headerType"] = "http"

    remark = cfg.get("remarks") or cfg.get("remark") or address
    query = urllib.parse.urlencode(params, safe="/:")
    fragment = urllib.parse.quote(str(remark))
    return f"vless://{uuid}@{address}:{port}?{query}#{fragment}"


def parse_configs(raw: str) -> list[str]:
    """Из сырого текста (JSON объект, массив, или несколько vless:// строк) → список vless ссылок."""
    raw = raw.strip()
    links: list[str] = []

    # Уже готовые vless ссылки построчно?
    if raw.startswith("vless://"):
        for line in raw.splitlines():
            line = line.strip()
            if line.startswith("vless://"):
                links.append(line)
        if links:
            return links

    # JSON
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Может это несколько JSON-объектов или смесь строк
        for line in raw.splitlines():
            line = line.strip()
            if line.startswith("vless://"):
                links.append(line)
        return links

    configs = data if isinstance(data, list) else [data]
    for cfg in configs:
        if isinstance(cfg, str) and cfg.startswith("vless://"):
            links.append(cfg)
        elif isinstance(cfg, dict):
            link = xray_config_to_vless(cfg)
            if link:
                links.append(link)
    return links


def replace_uuid(vless_link: str, new_uuid: str) -> str:
    """Заменить UUID в vless:// ссылке на персональный."""
    if not vless_link.startswith("vless://"):
        return vless_link
    rest = vless_link[len("vless://"):]
    at = rest.find("@")
    if at < 0:
        return vless_link
    return f"vless://{new_uuid}@{rest[at+1:]}"


def build_subscription(links: list[str]) -> str:
    """Собрать base64-подписку из списка vless ссылок (стандарт v2ray/sing-box)."""
    body = "\n".join(links)
    return base64.b64encode(body.encode()).decode()
