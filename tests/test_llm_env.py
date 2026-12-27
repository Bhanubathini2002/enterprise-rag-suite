"""deploy/llm_env.sh: Grok-proxy key copy with fixture files (fake values)."""

import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "llm_env.sh"
FAKE = "fake-fixture-key-12345"


def run(src: Path, dest: Path):
    return subprocess.run(
        ["bash", str(SCRIPT), str(src), str(dest)],
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_copies_key_without_printing(tmp_path):
    src, dest = tmp_path / "client.env", tmp_path / ".env"
    src.write_text(f"OTHER=1\nOPENAI_API_KEY={FAKE}\n")
    dest.write_text("API_KEY=app-key\n")
    r = run(src, dest)
    assert r.returncode == 0
    assert FAKE not in r.stdout and FAKE not in r.stderr  # never printed
    body = dest.read_text()
    assert f"LLM_API_KEY={FAKE}" in body
    assert "LLM_BASE_URL=https://grok.187-4-213-4.sslip.io/v1" in body
    assert "LLM_MODEL=grok-4.7" in body
    assert oct(dest.stat().st_mode)[-3:] == "600"


def test_existing_key_and_model_preserved(tmp_path):
    src, dest = tmp_path / "client.env", tmp_path / ".env"
    src.write_text(f"API_KEY={FAKE}\n")
    dest.write_text("LLM_API_KEY=already-set\nLLM_MODEL=custom-model\n")
    r = run(src, dest)
    assert r.returncode == 0 and FAKE not in r.stdout + r.stderr
    body = dest.read_text()
    assert "LLM_API_KEY=already-set" in body and FAKE not in body
    assert "LLM_MODEL=custom-model" in body


def test_quoted_and_export_forms(tmp_path):
    src, dest = tmp_path / "client.env", tmp_path / ".env"
    src.write_text(f'export GROK_API_KEY="{FAKE}"\n')
    dest.write_text("LLM_API_KEY=\n")  # empty placeholder replaced
    r = run(src, dest)
    assert r.returncode == 0
    assert f"LLM_API_KEY={FAKE}" in dest.read_text()


def test_missing_source_warns_and_continues(tmp_path):
    dest = tmp_path / ".env"
    dest.write_text("API_KEY=app-key\n")
    r = run(tmp_path / "absent.env", dest)
    assert r.returncode == 0  # deploy continues in extractive mode
    assert "extractive" in r.stderr
    assert "LLM_API_KEY=" not in dest.read_text()
