"""Credential files and the launcher handoff into the existing native Sandbox owners."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest
import test_bybit_demo_order_process as demo
import test_bybit_operator_order as testnet
from quant_engine import bybit_operator_launcher as launcher
from test_bybit_owner_process import _FIXTURE, _database, _drain_until_shutdown, _until
from test_paper_capability_process import free_port


def _credentials(path: Path, environment: str = "testnet") -> list[str]:
    fields = demo._frame() if environment == "demo" else {**_FIXTURE, "profile_ref": "fixture-profile"}
    uid = demo._UID if environment == "demo" else "81234567"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump({**fields, "environment": environment, "expected_uid": uid, "expected_parent_uid": None}, file)
    return ["--environment", environment, "--profile-ref", str(fields["profile_ref"]), "--credentials-file", str(path)]


def _start(common: list[str], path: Path, socket: Path) -> list[str]:
    demo_owner = common[1] == "demo"
    return [
        "start",
        *common,
        "--database",
        str(path),
        "--status-capability-socket",
        str(socket),
        "--session",
        demo._SESSION if demo_owner else "owner-fixture-session",
        "--account-ref",
        "demo-alias-fixture" if demo_owner else "fixture-account",
        "--reconcile-interval",
        "0.05",
    ]


def test_configure_writes_private_record_without_overwriting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prompts = iter((_FIXTURE["api_key"], _FIXTURE["api_secret"]))
    monkeypatch.setattr(launcher.getpass, "getpass", lambda _: next(prompts))
    path = tmp_path / "credential.json"
    command = [
        "configure",
        "--environment",
        "testnet",
        "--profile-ref",
        "fixture-profile",
        "--expected-uid",
        "81234567",
        "--credentials-file",
        str(path),
    ]
    launcher.main(command)
    original = path.read_bytes()
    assert path.stat().st_mode & 0o777 == 0o600
    assert json.loads(original)["api_key"] == _FIXTURE["api_key"]
    with pytest.raises(SystemExit, match="2"):
        launcher.main(command)
    assert path.read_bytes() == original
    captured = capsys.readouterr()
    assert _FIXTURE["api_key"] not in captured.out + captured.err
    assert _FIXTURE["api_secret"] not in captured.out + captured.err


@pytest.mark.parametrize("bad_record", ["permissions", "symlink", "environment", "duplicate"])
def test_invalid_record_is_refused_before_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], bad_record: str
) -> None:
    path = tmp_path / "credential.json"
    common = _credentials(path)
    if bad_record == "permissions":
        path.chmod(0o644)
    elif bad_record == "symlink":
        target = path.rename(tmp_path / "real.json")
        path.symlink_to(target)
    elif bad_record == "environment":
        common[1] = "demo"
    else:
        path.write_bytes(path.read_bytes()[:-1] + b',"expected_uid":"1"}')

    def unexpected_exec(*_: object) -> None:
        raise AssertionError("invalid source reached exec")

    monkeypatch.setattr(launcher.os, "execve", unexpected_exec)
    with pytest.raises(SystemExit, match="2"):
        launcher.main(_start(common, tmp_path / "owner.sqlite", tmp_path / "observe.sock"))
    output = capsys.readouterr().err
    assert output.startswith("Bybit owner setup failed.")
    assert _FIXTURE["api_secret"] not in output


def test_preflight_reports_only_sanitized_signed_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    common = _credentials(tmp_path / "credential.json", "demo")
    monkeypatch.setattr(launcher, "UrllibReadTransport", lambda **_: demo.DemoReports(tmp_path))
    launch = ["preflight", *common, "--symbol", "BTCUSDT"]
    launcher.main(launch)
    eligible = json.loads(capsys.readouterr().out)
    assert eligible == {
        "environment": "demo",
        "status": "eligible_for_reconciliation",
        "reason_codes": [],
        "funds_observed_positive": True,
        "order_submission_allowed": False,
    }

    (tmp_path / demo._KEY_SCOPE).touch()
    with pytest.raises(SystemExit, match="1"):
        launcher.main(launch)
    denied = json.loads(capsys.readouterr().out)
    assert denied["reason_codes"] == ["permissions_unknown_or_excessive"]
    assert denied["order_submission_allowed"] is False


_FIXTURE_EXEC = """
import os, pathlib, sys
from quant_engine import bybit_operator_launcher as launcher

fixture = pathlib.Path(sys.argv.pop(1))
real_exec = os.execve

def run_mock_owner(binary, command, env):
    environment = sys.argv[sys.argv.index('--environment') + 1]
    assert command[:4] == [binary, '-I', '-m', launcher._OWNER_MODULES[environment]]
    assert 'BYBIT_API_KEY' not in env
    assert all(not item.startswith('fixture-owner-') for item in command)
    code = 'import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); target = sys.argv.pop(1); sys.argv[0] = target; runpy.run_path(target, run_name="__main__")'
    real_exec(binary, [binary, '-I', '-c', code, str(fixture.parent), str(fixture), *command[4:]], env)

launcher.os.execve = run_mock_owner
launcher.main(sys.argv[1:])
"""


@pytest.mark.parametrize("environment", ["demo", "testnet"])
def test_launch_private_order_in_existing_nautilus_sandbox(tmp_path: Path, environment: str) -> None:
    is_demo = environment == "demo"
    fixture = Path(demo.__file__ if is_demo else testnet.__file__).resolve()
    common = _credentials(tmp_path / "credential.json", environment)
    path = _database(tmp_path)
    approval = demo._approval() if is_demo else testnet._approval()
    approval["expires_at_ms"] = time.time_ns() // 1_000_000 + 120_000
    grant = tmp_path / "operator-approval.json"
    with os.fdopen(os.open(grant, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump(approval, file)

    with tempfile.TemporaryDirectory(prefix="bq-launcher-", dir=Path("/tmp").resolve()) as directory:
        endpoint = Path(directory) / "private" / "status.sock"
        port = free_port()
        args = [
            *_start(common, path, endpoint),
            "--status-port",
            str(port),
            "--native-symbol",
            "BTCUSDT",
            "--approved-order-file",
            str(grant),
        ]
        env = {"PATH": os.environ["PATH"], demo._FLAGS_DIRECTORY: str(tmp_path), "BYBIT_API_KEY": "ambient-test-value"}
        worker = subprocess.Popen(
            [sys.executable, "-I", "-c", _FIXTURE_EXEC, str(fixture), *args],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        try:
            if is_demo:
                demo._until_demo(worker, lambda row: row.get("operator_order_outcome") == "handed_off")
                with _drain_until_shutdown(worker) as logs:
                    (tmp_path / demo._REPORT).touch()
                    result = demo._receipt(f"http://127.0.0.1:{port}", endpoint, frozenset({"filled"}))
                    assert result["cumulative_filled"] == "0.001"
                    assert (tmp_path / demo._SEND_TRACE).read_text().splitlines() == ["send"]
                out, errors = logs.result()
                fake_secret = demo._SECRET
            else:
                results = _until(worker, lambda row: testnet._result(row, "command_state", "filled"), timeout=40)
                assert testnet._result(results[-1], "cumulative_filled", "0.001")
                worker.send_signal(signal.SIGTERM)
                out, errors = worker.communicate(timeout=12)
                fake_secret = _FIXTURE["api_secret"].encode()
            assert worker.returncode == 0
            assert fake_secret not in out + errors
            assert not endpoint.exists()
        finally:
            if worker.poll() is None:
                worker.kill()
                worker.communicate(timeout=5)
