"""Lab agent helpers: raw request handling for the device's scripted traffic + repeater."""

from __future__ import annotations

import pytest

from runner.lab.agent import proxy_form, request_key, target_for, task_meta
from runner.lab.proxy_addon import parse_raw_request
from runner.lab.proxy_addon import API_HOST_PORT, LabProxy


def test_proxy_form_makes_absolute_url_and_closes():
    raw = "GET /orders/7?x=1 HTTP/1.1\nHost: 10.0.2.2:8091\nConnection: keep-alive\n\n"
    out = proxy_form(raw)
    first, rest = out.split("\r\n", 1)
    assert first == "GET http://10.0.2.2:8091/orders/7?x=1 HTTP/1.1"
    assert "Connection: close" in rest and "keep-alive" not in rest
    assert out.endswith("\r\n\r\n")


def test_proxy_routes_the_staging_api_name_to_the_host_service(monkeypatch):
    import runner.lab.proxy_addon as addon

    class Req:
        host = "api-staging.vaultbank.example"
        port = 80
        pretty_host = host
        headers = {"host": "api-staging.vaultbank.example:80"}

    class Flow:
        request = Req()
        metadata: dict = {}
        response = None

    addon.LabProxy._route(Flow())
    assert Flow.request.host == "127.0.0.1"
    assert Flow.request.port == API_HOST_PORT
    # A snipping proxy keeps the name the client used in the Host header.
    assert Flow.request.headers["host"] == "api-staging.vaultbank.example:80"


def test_proxy_form_sets_content_length_for_body():
    out = proxy_form("POST /v1/login HTTP/1.1\nHost: api.vaultbank.example\n\n{\"u\":\"é\"}")
    assert "Content-Length: 10" in out  # bytes, not characters
    assert out.endswith('{"u":"é"}')


def test_proxy_form_leaves_connect_alone():
    out = proxy_form("CONNECT cdn.vaultbank.example:443 HTTP/1.1\nHost: cdn.vaultbank.example:443\n\n")
    assert out.startswith("CONNECT cdn.vaultbank.example:443 HTTP/1.1\r\n")
    assert "Connection: close" not in out


@pytest.mark.parametrize(
    "raw,key",
    [
        ("POST /v1/login?a=b HTTP/1.1\nHost: api.x.example:80\n\n", ("POST", "api.x.example", "/v1/login")),
        ("GET http://t.example/p HTTP/1.1\n\n", ("GET", "t.example", "/p")),
    ],
)
def test_request_key(raw, key):
    assert request_key(raw) == key


def test_parse_raw_request_roundtrip():
    m, p, v, h, b = parse_raw_request("PUT /a HTTP/1.1\r\nX-A: 1\r\nHost: h\r\n\r\nbody")
    assert (m, p, v, b) == ("PUT", "/a", "HTTP/1.1", b"body")
    assert ("X-A", "1") in h


def test_parse_raw_request_rejects_garbage():
    with pytest.raises(ValueError):
        parse_raw_request("nonsense")


def test_task_meta_rejects_traversal():
    with pytest.raises(ValueError):
        task_meta("../etc")


def test_target_defaults_to_vaultbank(tmp_path):
    pkg, apk, act = target_for(tmp_path, {})
    assert pkg == "org.masdojo.vaultbank" and act is None


def test_scripted_traffic_is_tagged_for_canned_responses():
    raw = "POST /v1/login HTTP/1.1\nHost: api.vaultbank.example\n\nx=1"
    assert "X-MASDojo-Scripted: 1" in proxy_form(raw, scripted=True)
    assert "X-MASDojo-Scripted" not in proxy_form(raw)


def test_a_wrong_value_says_why_without_the_answer():
    import base64
    from runner.graders import why_wrong

    exp = "MASDOJO{l4b_r34dy_a2a71787dd42}"
    cases = {
        exp.lower(): "capitalisation",
        base64.b64encode(exp.encode()).decode(): "still encoded",
        f"the flag is {exp}": "extra text",
        exp[:12]: "only part",
        "MASDOJO{someone_elses}": "Right format",
        "nope": "not the value",
    }
    for sub, why in cases.items():
        msg = why_wrong(sub, exp)
        assert why in msg, (sub, msg)
        assert exp not in msg
