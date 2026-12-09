from app.adapters.converter.converters import convert
from app.adapters.subscription.parsers import parse_subscription

SAMPLE = """vless://11111111-2222-3333-4444-555555555555@example.com:443?type=ws&security=tls&sni=example.com&path=%2Fws#Test-VLESS
trojan://secretpass@trojan.example.com:443?type=tcp&sni=trojan.example.com#Test-Trojan
"""


def test_base64_roundtrip():
    nodes, _, _ = parse_subscription(SAMPLE)
    result = convert(nodes, "base64")
    reparsed, errors, _ = parse_subscription(result.content)
    assert len(reparsed) == 2
    assert not errors


def test_clash_output_contains_proxies():
    nodes, _, _ = parse_subscription(SAMPLE)
    result = convert(nodes, "clash")
    assert "proxies:" in result.content
    assert "Test-VLESS" in result.content
    assert result.skipped == []


def test_singbox_output_is_json():
    import json

    nodes, _, _ = parse_subscription(SAMPLE)
    result = convert(nodes, "singbox")
    data = json.loads(result.content)
    assert data["outbounds"]
