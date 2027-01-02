import json
from unittest.mock import patch

from genesis_model.cli import main


def test_doctor_reports_agent_backend_readiness_without_printing_secret(
    monkeypatch, capsys, tmp_path
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GENESIS_API_KEY", "do-not-print-this")
    with patch("genesis_model.cli.shutil.which", return_value=None):
        assert main(["doctor"]) == 0

    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["agent_backends"] == {
        "documented_checkpoint": {
            "path": "runs/local_1m_clean/genesis.pt",
            "present": False,
        },
        "ollama_command_available": False,
        "remote_api_key_configured": True,
    }
    assert "do-not-print-this" not in output


def test_doctor_reports_local_ollama_command(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GENESIS_API_KEY", raising=False)
    with patch("genesis_model.cli.shutil.which", return_value="/usr/bin/ollama"):
        assert main(["doctor"]) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["agent_backends"]["ollama_command_available"] is True
    assert report["agent_backends"]["remote_api_key_configured"] is False
