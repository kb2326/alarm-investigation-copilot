"""Packaging checks (PKG-01, PKG-02, PKG-03): the Compose stack, health checks, start order,
the SSE proxy and the shell-script line endings. These read the files; the CI job builds them."""

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
SERVICES = {"simulator", "mcp-server", "retrieval", "backend", "gui"}


def _compose() -> dict[str, Any]:
    loaded = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _services() -> dict[str, Any]:
    services = _compose()["services"]
    assert isinstance(services, dict)
    return services


def _seconds(value: str) -> float:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(s|m)", value)
    assert match, f"unparsable duration {value!r}"
    return float(match.group(1)) * (60 if match.group(2) == "m" else 1)


def test_compose_has_five_services_with_healthchecks() -> None:
    services = _services()
    assert set(services) == SERVICES
    for name, svc in services.items():
        assert "healthcheck" in svc, f"{name} has no healthcheck"


def test_compose_start_order() -> None:
    services = _services()

    def waits_on(name: str) -> dict[str, str]:
        deps = services[name]["depends_on"]
        assert all(d["condition"] == "service_healthy" for d in deps.values())
        return {k: d["condition"] for k, d in deps.items()}

    assert set(waits_on("backend")) == {"mcp-server", "retrieval"}
    assert set(waits_on("gui")) == {"backend"}
    assert set(waits_on("mcp-server")) == {"simulator"}


def test_backend_has_no_alarm_api_credentials() -> None:
    """CLAUDE.md hard rule: the backend reaches the Alarm API only through MCP. A shared
    `env_file: .env` would hand it ALARM_API_TOKEN, so each service lists its own variables."""
    for name, svc in _services().items():
        assert "env_file" not in svc, f"{name} must not use env_file (it would leak the token)"
    backend_env = _services()["backend"]["environment"]
    assert "ALARM_API_TOKEN" not in backend_env
    assert "ALARM_API_BASE_URL" not in backend_env
    assert backend_env["MCP_SERVER_URL"] == "http://mcp-server:9000/mcp"
    assert backend_env["RETRIEVAL_URL"] == "http://retrieval:8100"
    mcp_env = _services()["mcp-server"]["environment"]
    assert "mcp-server:*" in mcp_env["MCP_ALLOWED_HOSTS"]
    assert mcp_env["ALARM_API_BASE_URL"].startswith("http://simulator:")


def test_alarm_api_network_is_isolated() -> None:
    """Spec 10 and the CLAUDE.md hard rule: the backend has no route to the Alarm API."""
    compose = _compose()
    assert compose["networks"]["alarm-net"]["internal"] is True
    nets = {name: set(svc.get("networks", ["default"])) for name, svc in _services().items()}
    assert nets["simulator"] == {"alarm-net"}
    assert nets["mcp-server"] == {"alarm-net", "app-net"}
    assert "alarm-net" not in nets["backend"] and "alarm-net" not in nets["gui"]
    assert "alarm-net" not in nets["retrieval"]
    assert "app-net" in nets["gui"], "the GUI publishes a host port, so it needs a normal network"
    assert "internal" not in (compose["networks"]["app-net"] or {})


def test_gui_build_skips_install_scripts() -> None:
    dockerfile = (ROOT / "apps/frontend/Dockerfile").read_text(encoding="utf-8")
    assert "npm ci --ignore-scripts" in dockerfile


def test_compose_retrieval_healthcheck_allows_model_download() -> None:
    check = _services()["retrieval"]["healthcheck"]
    assert _seconds(str(check["start_period"])) >= 120


def test_nginx_streams_sse() -> None:
    conf = (ROOT / "apps/frontend/nginx.conf").read_text(encoding="utf-8")
    block = conf.split("location /api/", 1)[1].split("}", 1)[0]
    assert "proxy_buffering off" in block
    timeout = re.search(r"proxy_read_timeout\s+(\d+)s", block)
    assert timeout and int(timeout.group(1)) >= 180
    # Re-resolve through Docker DNS so a recreated backend does not break the proxy; the variable
    # form of proxy_pass keeps the /api path as it came in.
    assert "resolver 127.0.0.11" in block
    assert "proxy_pass $backend_upstream;" in block
    assert re.search(r"set \$backend_upstream http://backend:8080;", block)


def test_shell_scripts_are_lf() -> None:
    attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "*.sh text eol=lf" in attributes
    scripts = [
        p for p in ROOT.rglob("*.sh") if "node_modules" not in p.parts and ".venv" not in p.parts
    ]
    assert scripts
    for script in scripts:
        assert b"\r\n" not in script.read_bytes(), f"{script} has CRLF line endings"


def test_env_example_documents_compose_variables() -> None:
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    used = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", compose))
    assert used
    for name in sorted(used):
        assert f"{name}=" in env_example, f".env.example misses {name}"


def test_frontend_has_its_own_dockerignore() -> None:
    """The GUI build context is apps/frontend, so the root .dockerignore does not apply there;
    without this the host's node_modules (Windows binaries) would overwrite `npm ci`."""
    lines = (ROOT / "apps/frontend/.dockerignore").read_text(encoding="utf-8").split()
    assert {"node_modules", "dist"} <= set(lines)


def test_gui_port_binds_loopback_by_default() -> None:
    """The GUI has no login and spends the user's LLM credit: publish on loopback unless asked."""
    ports = _services()["gui"]["ports"]
    assert len(ports) == 1
    assert str(ports[0]).startswith("${GUI_BIND:-127.0.0.1}:")
    assert "GUI_BIND=127.0.0.1" in (ROOT / ".env.example").read_text(encoding="utf-8")


def test_retrieval_execs_server_so_signals_arrive() -> None:
    command = _services()["retrieval"]["command"]
    assert "exec python -m rag.retrieval" in command[-1]
