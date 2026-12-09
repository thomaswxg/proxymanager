from app.adapters.subscription.parsers import parse_subscription


SAMPLE = """vless://11111111-2222-3333-4444-555555555555@example.com:443?type=ws&security=tls&sni=example.com&path=%2Fws#Test-VLESS
trojan://secretpass@trojan.example.com:443?type=tcp&sni=trojan.example.com#Test-Trojan
ss://YWVzLTI1Ni1nY206cGFzc3dvcmQ=@1.2.3.4:8388#Test-SS
hysteria2://pass123@hy.example.com:8443?sni=hy.example.com#Test-HY2
"""


def test_parse_uri_list():
    nodes, errors, fmt = parse_subscription(SAMPLE)
    assert fmt == "uri_list"
    assert len(nodes) == 4
    assert not errors
    assert {n.protocol for n in nodes} == {"vless", "trojan", "ss", "hysteria2"}
    assert nodes[0].tls_enabled is True
    assert nodes[0].network_options["path"] == "/ws"


def test_normalized_hash_is_stable_across_names():
    nodes, _, _ = parse_subscription(SAMPLE)
    first = nodes[0]
    second = nodes[0]
    second.name = "renamed"
    assert first.normalized_hash() == second.normalized_hash()


def test_bad_line_does_not_break_batch():
    text = SAMPLE + "vless://broken\nvmess://not-base64\n"
    nodes, errors, _ = parse_subscription(text)
    assert len(nodes) == 4
    assert len(errors) == 2
    assert {e["code"] for e in errors} >= {"INVALID_URI", "INVALID_VMESS"}


def test_base64_wrapped_subscription():
    import base64

    encoded = base64.b64encode(SAMPLE.encode()).decode()
    nodes, errors, _ = parse_subscription(encoded)
    assert len(nodes) == 4
    assert not errors
