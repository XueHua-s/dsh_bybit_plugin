"""Credential files and the launcher handoff into the existing native Sandbox owners."""

import base64
import json
import os
import pty
import re
import select
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path

import pytest
import test_bybit_demo_order_process as demo
import test_bybit_operator_order as testnet
from quant_engine import bybit_operator_launcher as launcher
from quant_engine import bybit_owner_handoff as handoff
from quant_engine.bybit_private_frame import parse_profile_credential
from quant_engine.credential_encryption import seal_document
from quant_engine.credential_key_store import KEY_FILE_ENV
from test_bybit_owner_process import _FIXTURE, _database, _drain_until_shutdown, _until
from test_paper_capability_process import free_port


@pytest.fixture(autouse=True)
def external_vault_mount(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    mount = tmp_path_factory.mktemp("isolated-vault-mount") / "master"
    mount.write_bytes(base64.b64encode(bytes(range(32))))
    mount.chmod(0o600)
    monkeypatch.setenv(KEY_FILE_ENV, str(mount))


def _credentials(path: Path, environment: str = "testnet") -> list[str]:
    fields = demo._frame() if environment == "demo" else {**_FIXTURE, "profile_ref": "fixture-profile"}
    uid = demo._UID if environment == "demo" else "81234567"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump({**fields, "environment": environment, "expected_uid": uid, "expected_parent_uid": None}, file)
    return ["--environment", environment, "--profile-ref", str(fields["profile_ref"]), "--credentials-file", str(path)]


def _oauth_credentials(path: Path, *, record_env: str = "testnet", uid: str = "81234567") -> list[str]:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump({"apiKey": _FIXTURE["api_key"], "apiSecret": _FIXTURE["api_secret"], "env": record_env}, file)
    return [
        "--environment",
        "testnet",
        "--profile-ref",
        "fixture-profile",
        "--oauth-credentials-file",
        str(path),
        "--expected-uid",
        uid,
    ]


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
    assert json.loads(original)["format"] == "bybit-quant-secret-v1"
    assert _FIXTURE["api_key"].encode() not in original and _FIXTURE["api_secret"].encode() not in original
    assert launcher._read_credentials(path, "testnet", "fixture-profile").api_key == _FIXTURE["api_key"]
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


def test_oauth_preflight_reuses_selected_keys_but_requires_signed_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "oauth-selected.json"
    common = _oauth_credentials(source)
    original = source.read_bytes()
    monkeypatch.setattr(launcher, "UrllibReadTransport", lambda **_: testnet._OrderTransport())
    launcher.main(["preflight", *common, "--symbol", "BTCUSDT"])
    assert json.loads(capsys.readouterr().out)["status"] == "eligible_for_reconciliation"
    with pytest.raises(SystemExit, match="1"):
        launcher.main(["preflight", *common[:-1], "81234569", "--symbol", "BTCUSDT"])
    assert json.loads(capsys.readouterr().out)["reason_codes"] == ["identity_mismatch"]
    assert source.read_bytes() == original


@pytest.mark.parametrize(
    "case", ["live_marker", "demo_destination", "missing_uid", "wide_permissions", "other_selection"]
)
def test_oauth_rejects_incompatible_or_unbound_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    source = tmp_path / "oauth-selected.json"
    common = _oauth_credentials(source, record_env="live" if case == "live_marker" else "testnet")
    if case == "demo_destination":
        common[1] = "demo"
    elif case == "missing_uid":
        common = common[:-2]
    elif case == "wide_permissions":
        source.chmod(0o644)
    elif case == "other_selection":
        record = json.loads(source.read_text())
        source.write_text(json.dumps({**record, "sub_member_id": "81234568"}))
    original = source.read_bytes()

    def unexpected_transport(**_: object) -> None:
        pytest.fail("Rejected OAuth input opened the signed transport")

    monkeypatch.setattr(launcher, "UrllibReadTransport", unexpected_transport)
    with pytest.raises(SystemExit, match="2"):
        launcher.main(["preflight", *common, "--symbol", "BTCUSDT"])
    assert source.read_bytes() == original


def _dsh_link_args() -> list[str]:
    return ["link-dsh", "--profile-ref", "testnet-dsh", "--expected-uid", "81234567"]


@pytest.mark.parametrize("environment", ["testnet", "demo"])
def test_scope_approval_refuses_independently_issued_owner_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    common = _credentials(tmp_path / "credential.json", environment)

    def unexpected_transport(**_: object) -> None:
        pytest.fail("A non-OAuth profile opened the signed transport with scope approval")

    monkeypatch.setattr(launcher, "UrllibReadTransport", unexpected_transport)
    with pytest.raises(SystemExit, match="2"):
        launcher.main(["preflight", *common, "--symbol", "BTCUSDT", "--accept-testnet-oauth-scopes"])


def test_scope_approval_is_carried_in_the_private_testnet_credential_frame(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    common = _oauth_credentials(tmp_path / "oauth-selected.json")

    def inspect_frame(_binary: str, command: list[str], _env: dict[str, str]) -> None:
        raw = os.read(int(command[command.index("--credentials-fd") + 1]), 1024)
        accepted = parse_profile_credential(raw, "fixture-profile", environment="testnet")
        assert accepted.approved_oauth_uid == "81234567"
        with pytest.raises(ValueError, match="invalid private credential frame"):
            parse_profile_credential(raw, "other-profile", environment="testnet")
        with pytest.raises(ValueError, match="invalid private credential frame"):
            parse_profile_credential(raw, "fixture-profile", environment="demo")
        raise SystemExit(0)

    monkeypatch.setattr(launcher.os, "execve", inspect_frame)
    with pytest.raises(SystemExit, match="0"):
        launcher.main(
            [*_start(common, tmp_path / "ledger.sqlite", tmp_path / "status.sock"), "--accept-testnet-oauth-scopes"]
        )


def test_dsh_link_requires_a_local_terminal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(launcher.sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit, match="2"):
        launcher.main(_dsh_link_args())
    assert not (tmp_path / ".local").exists()


def test_dsh_link_expiration_unpublishes_the_listener(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(handoff, "_LINK_SECONDS", 0.05)
    folders: list[Path] = []

    def show(code: str) -> None:
        folders.append(Path("/tmp").resolve() / f"bq-oauth-{code.split('.', 1)[0]}")

    def unexpected_commit(_: str, __: str) -> None:
        pytest.fail("Expired handoff was persisted")

    with pytest.raises(TimeoutError):
        handoff.receive_bybit_owner_grant("81234567", show, unexpected_commit, environment="testnet")
    assert len(folders) == 1 and not folders[0].exists()


def _read_link_code(terminal: int) -> str:
    deadline = time.monotonic() + 12
    data = bytearray()
    while (remaining := deadline - time.monotonic()) > 0:
        if not select.select([terminal], [], [], remaining)[0]:
            break
        data.extend(os.read(terminal, 512))
        if len(data) > 4096:
            break
        match = re.search(rb"DSH Settings link code: ([a-z0-9_]{6,16}\.[a-f0-9]{48})\r?\n", data)
        if match is not None:
            return match[1].decode("ascii")
    raise AssertionError("Native launcher issued no link code")


@pytest.mark.skipif(os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1", reason="requires the built DSH Host")
def test_dsh_link_reuses_managed_oauth_after_host_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = Path(__file__).resolve().parents[4]
    local_env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"], KEY_FILE_ENV: os.environ[KEY_FILE_ENV]}
    record = tmp_path / ".local/state/bybit-quant/bybit-owners/testnet/testnet-dsh.json"
    master, slave = pty.openpty()
    with subprocess.Popen(
        [sys.executable, "-I", "-m", "quant_engine.bybit_operator_launcher", *_dsh_link_args()],
        env=local_env,
        stdin=slave,
        stdout=slave,
        stderr=slave,
    ) as worker:
        os.close(slave)
        try:
            code = _read_link_code(master)
            endpoint = Path("/tmp").resolve() / f"bq-oauth-{code.split('.', 1)[0]}" / "owner.sock"
            assert endpoint.stat().st_mode & 0o777 == 0o600
            fixture = json.dumps({"link": code, "pair": _FIXTURE}).encode()
            for mode in ("wrong-environment", "other-uid", "wrong-code", "valid", "replay"):
                result = subprocess.run(
                    [
                        "node",
                        "apps/dsh-plugin/test/bybit-owner-handoff-process.ts",
                        str(tmp_path),
                        mode,
                        "live" if mode == "wrong-environment" else "testnet",
                    ],
                    cwd=root,
                    env=local_env,
                    input=fixture,
                    capture_output=True,
                    timeout=8,
                    check=False,
                )
                assert result.returncode == 0 and result.stdout == b"built_host_bybit_owner_handoff_ok\n", (
                    mode,
                    result.returncode,
                    re.findall(rb"bybit-owner-handoff-process\.ts:\d+:\d+", result.stderr)[:3],
                )
                if mode == "valid":
                    assert worker.wait(timeout=4) == 0
                elif mode != "replay":
                    assert worker.poll() is None and not record.exists()
        finally:
            if worker.poll() is None:
                worker.kill()
            os.close(master)

    assert not endpoint.parent.exists()
    assert record.stat().st_mode & 0o777 == 0o600
    original = record.read_bytes()
    assert json.loads(original)["format"] == "bybit-quant-secret-v1"
    assert _FIXTURE["api_key"].encode() not in original and _FIXTURE["api_secret"].encode() not in original
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(launcher, "UrllibReadTransport", lambda **_: testnet._OrderTransport())
    preflight = ["preflight", "--environment", "testnet", "--profile-ref", "testnet-dsh", "--symbol", "BTCUSDT"]
    launcher.main(preflight)
    eligible = json.loads(capsys.readouterr().out)
    assert eligible["status"] == "eligible_for_reconciliation"
    assert eligible["order_submission_allowed"] is False

    class TransferScope(testnet._OrderTransport):
        def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
            response = super().get(url, query, headers, timeout_seconds)
            if url.endswith("/query-api"):
                body = json.loads(response)
                body["result"]["parentUid"] = "81230000"
                body["result"]["permissions"]["Wallet"] = ["AccountTransfer"]
                return json.dumps(body).encode()
            return response

    monkeypatch.setattr(launcher, "UrllibReadTransport", lambda **_: TransferScope())
    with pytest.raises(SystemExit, match="1"):
        launcher.main(preflight)
    denied = capsys.readouterr()
    assert json.loads(denied.out)["reason_codes"] == ["permissions_unknown_or_excessive"]
    launcher.main([*preflight, "--accept-testnet-oauth-scopes"])
    assert json.loads(capsys.readouterr().out)["status"] == "eligible_for_reconciliation"
    with pytest.raises(SystemExit, match="2"):
        launcher.main(_dsh_link_args())
    assert record.read_bytes() == original
    assert code not in denied.out + denied.err


_FIXTURE_EXEC = """
import os, pathlib, sys
from quant_engine import bybit_operator_launcher as launcher

fixture = pathlib.Path(sys.argv.pop(1))
real_exec = os.execve

def run_mock_owner(binary, command, env):
    environment = sys.argv[sys.argv.index('--environment') + 1]
    assert command[:4] == [binary, '-I', '-m', launcher._OWNER_MODULES[environment]]
    assert 'BYBIT_API_KEY' not in env
    assert 'BYBIT_OAUTH_ACCESS_TOKEN' not in env
    assert all(not item.startswith('fixture-owner-') for item in command)
    code = 'import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); target = sys.argv.pop(1); sys.argv[0] = target; runpy.run_path(target, run_name="__main__")'
    real_exec(binary, [binary, '-I', '-c', code, str(fixture.parent), str(fixture), *command[4:]], env)

launcher.os.execve = run_mock_owner
launcher.main(sys.argv[1:])
"""


@pytest.mark.parametrize(("environment", "source"), [("demo", "owner"), ("testnet", "owner"), ("testnet", "oauth")])
@pytest.mark.parametrize("encrypted", [False, True])
def test_launch_private_order_in_existing_nautilus_sandbox(
    tmp_path: Path, environment: str, source: str, encrypted: bool
) -> None:
    is_demo = environment == "demo"
    fixture = Path(demo.__file__ if is_demo else testnet.__file__).resolve()
    path = tmp_path / "credential.json"
    common = _oauth_credentials(path) if source == "oauth" else _credentials(path, environment)
    if encrypted:
        from typing import cast

        from quant_engine.credential_encryption import SecretEnvironment

        document = json.loads(path.read_bytes())
        path.write_bytes(
            seal_document(
                document,
                purpose="bybit-credentials" if source == "oauth" else "native-owner",
                environment=cast(SecretEnvironment, environment),
                context="" if source == "oauth" else str(document["profile_ref"]),
                storage_path=path,
            )
        )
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
        env = {
            "PATH": os.environ["PATH"],
            KEY_FILE_ENV: os.environ[KEY_FILE_ENV],
            demo._FLAGS_DIRECTORY: str(tmp_path),
            "BYBIT_API_KEY": "ambient-test-value",
            "BYBIT_OAUTH_ACCESS_TOKEN": "ambient-test-value",
        }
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
