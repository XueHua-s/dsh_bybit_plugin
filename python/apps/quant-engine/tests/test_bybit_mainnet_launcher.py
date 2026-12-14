"""Exercise the Mainnet launcher's FIFO boundary without connecting to Bybit."""

import json
import os
import pty
import stat
import subprocess
import sys
from base64 import b64encode
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Never

import pytest
from quant_engine import bybit_mainnet_bootstrap, bybit_mainnet_launcher, bybit_private_frame
from quant_engine.credential_encryption import seal_document
from quant_engine.credential_key_store import KEY_FILE_ENV
from test_bybit_mainnet_preflight import _KEY, _PROFILE, _SECRET, _SECRETS, FixtureTransport
from test_bybit_operator_launcher import _read_link_code


class _ExecIntercepted(Exception):
    pass


def _credential_source(
    path: Path, environment: str = "live", *, api_key: str = _KEY, api_secret: str = _SECRET.decode("ascii")
) -> Path:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
        json.dump({"env": environment, "apiKey": api_key, "apiSecret": api_secret}, handle)
    return path


def _binding(source: Path) -> list[str]:
    return [
        "--credentials-file",
        str(source),
        "--expected-uid",
        _PROFILE.expected_uid,
        "--profile-ref",
        _PROFILE.profile_ref,
        "--symbol",
        "BTCUSDT",
    ]


def _oauth_source(root: Path, monkeypatch: pytest.MonkeyPatch, uid: str) -> Path:
    with os.fdopen(os.open(root / "vault-key", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(b64encode(bytes(range(32))))
    monkeypatch.setenv(KEY_FILE_ENV, str(root / "vault-key"))
    account_dir = root / "live"
    account_dir.mkdir(mode=0o700)
    path = account_dir / "credentials.json"
    encrypted = seal_document(
        {"env": "live", "sub_member_id": uid, "apiKey": _KEY, "apiSecret": _SECRET.decode("ascii")},
        purpose="bybit-credentials",
        environment="live",
        storage_path=path,
    )
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(encrypted)
    return path


@pytest.mark.parametrize(("command", "manual"), [("preflight", False), ("start", False), ("start", True)])
@pytest.mark.parametrize("oauth", [False, True], ids=["legacy", "oauth"])
def test_mainnet_launch_transfers_credentials_and_policy_through_distinct_fifos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, manual: bool, oauth: bool
) -> None:
    source = (
        _oauth_source(tmp_path, monkeypatch, _PROFILE.expected_uid)
        if oauth
        else _credential_source(tmp_path / "credentials.json")
    )
    args = [command, *_binding(source)]
    args.extend(["--proxy-url", "http://127.0.0.1:4321/"])
    policy_payload = b'{"fixture":true}'
    if command == "start":
        policy = tmp_path / "policy.json"
        with os.fdopen(os.open(policy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
            handle.write(policy_payload)
        args.extend(
            [
                "--database",
                str(tmp_path / "native.sqlite"),
                "--session",
                "fixture-session",
                "--account-ref",
                "fixture-account",
                "--control-policy-file",
                str(policy),
                "--status-capability-socket",
                str(tmp_path / "observe.sock"),
                "--control-capability-socket",
                str(tmp_path / "control.sock"),
                *(
                    ["--symbol", "ETHUSDT", "--manual-approval-symbol", "BTCUSDT"]
                    if manual
                    else ["--proposal-capability-socket", str(tmp_path / "proposal.sock")]
                ),
            ]
        )

    def inspect_exec(_path: str, argv: Sequence[str], env: Mapping[str, str]) -> Never:
        module = "bybit_mainnet_owner" if command == "start" else "bybit_mainnet_bootstrap"
        assert argv[1:4] == ["-I", "-m", f"quant_engine.{module}"]
        assert "--symbol=BTCUSDT" in argv
        assert "--proxy-url=http://127.0.0.1:4321" in argv
        assert f"--expected-uid={_PROFILE.expected_uid}" in argv
        assert not any(_KEY in argument or _SECRET.decode("ascii") in argument for argument in argv)
        assert not any(str(source) in argument for argument in argv)
        assert "BYBIT_MAINNET_API_SECRET" not in env
        credentials_fd = int(argv[argv.index("--credentials-fd") + 1])
        assert os.get_inheritable(credentials_fd) and stat.S_ISFIFO(os.fstat(credentials_fd).st_mode)
        credential = bybit_private_frame.read_profile_credential(
            os.dup(credentials_fd), _PROFILE.profile_ref, environment="mainnet"
        )
        resolved = credential.resolve(_PROFILE.profile_ref)
        assert resolved is not None and resolved.api_key == _KEY and resolved.api_secret == _SECRET
        if command == "start":
            if manual:
                assert "--symbol=ETHUSDT" in argv
                assert "--manual-approval-symbol=BTCUSDT" in argv
            else:
                assert "--proposal-capability-socket=" + str(tmp_path / "proposal.sock") in argv
            policy_fd = int(argv[argv.index("--control-policy-fd") + 1])
            assert policy_fd != credentials_fd and os.get_inheritable(policy_fd)
            assert bybit_private_frame.read_private_frame(os.dup(policy_fd), 16_384) == policy_payload
        else:
            assert "--control-policy-fd" not in argv
        raise _ExecIntercepted

    monkeypatch.setenv("BYBIT_MAINNET_API_SECRET", "unused-fixture-secret")
    monkeypatch.setattr(bybit_private_frame.os, "execve", inspect_exec)
    with pytest.raises(_ExecIntercepted):
        bybit_mainnet_launcher.main(args)


def test_mainnet_launcher_refuses_a_testnet_source_before_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = _credential_source(tmp_path / "credentials.json", environment="testnet")

    def unexpected_exec(*_: object) -> Never:
        pytest.fail("Rejected credential source reached exec")

    monkeypatch.setattr(bybit_private_frame.os, "execve", unexpected_exec)
    with pytest.raises(SystemExit, match="2"):
        bybit_mainnet_launcher.main(["preflight", *_binding(source)])
    assert capsys.readouterr().err.startswith("Mainnet launcher rejected the local credential source")


def test_mainnet_launcher_refuses_an_oauth_source_for_another_uid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _oauth_source(tmp_path, monkeypatch, _PROFILE.expected_uid + "0")

    def unexpected_exec(*_: object) -> Never:
        pytest.fail("Mismatched OAuth account reached exec")

    monkeypatch.setattr(bybit_private_frame.os, "execve", unexpected_exec)
    with pytest.raises(SystemExit, match="2"):
        bybit_mainnet_launcher.main(["preflight", *_binding(source)])


@pytest.mark.parametrize("command", ["preflight", "start"])
@pytest.mark.parametrize("reference", ["retired", "distinct", "wrong-environment", "missing"])
def test_mainnet_launcher_compares_retired_key_before_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], command: str, reference: str
) -> None:
    source = _oauth_source(tmp_path, monkeypatch, _PROFILE.expected_uid)
    retired = tmp_path / "retired.json"
    retired_secret = "mock-retired-signing-secret-material"
    retired_key = _KEY if reference == "retired" else "mock-retired-signing-key"
    if reference != "missing":
        _credential_source(
            retired,
            "testnet" if reference == "wrong-environment" else "live",
            api_key=retired_key,
            api_secret=retired_secret,
        )
    args = [command, *_binding(source), "--replaces-credentials-file", str(retired)]
    if command == "start":
        args.extend(["--database", str(tmp_path / "native.sqlite"), "--session", "test", "--account-ref", "fixture"])

    def inspect_exec(_module: str, argv: Sequence[str], frames: Sequence[tuple[str, bytes]]) -> Never:
        assert reference == "distinct"
        assert all("credentials-file" not in part and str(retired) not in part for part in argv)
        assert len(frames) == 1 and frames[0][0] == "--credentials-fd"
        frame = json.loads(frames[0][1])
        assert frame["api_key"] == _KEY and frame["api_secret"] == _SECRET.decode("ascii")
        raise _ExecIntercepted

    monkeypatch.setattr(bybit_mainnet_launcher, "exec_with_private_frames", inspect_exec)
    if reference == "distinct":
        with pytest.raises(_ExecIntercepted):
            bybit_mainnet_launcher.main(args)
        assert capsys.readouterr() == ("", "")
    else:
        with pytest.raises(SystemExit, match="2"):
            bybit_mainnet_launcher.main(args)
        error = capsys.readouterr().err
        assert all(value not in error for value in (_KEY, retired_key, retired_secret, str(retired)))
        if reference == "retired":
            assert error == "Mainnet launcher refused the retired Bybit signing key.\n"


def _link_args(source: Path) -> list[str]:
    return ["link-dsh", *_binding(source)[:-2]]


@pytest.mark.parametrize("terminal", [True, False], ids=["existing-record", "no-terminal"])
def test_mainnet_link_refuses_existing_record_or_unattended_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, terminal: bool
) -> None:
    source = tmp_path / "credentials.json"
    prior = _credential_source(source).read_bytes() if terminal else None
    monkeypatch.setattr(bybit_mainnet_launcher.sys.stdin, "isatty", lambda: terminal)
    monkeypatch.setattr(bybit_mainnet_launcher.sys.stdout, "isatty", lambda: terminal)

    def unexpected_handoff(*_: object, **__: object) -> Never:
        pytest.fail("Refused Mainnet link opened a listener")

    monkeypatch.setattr(bybit_mainnet_launcher, "receive_bybit_owner_grant", unexpected_handoff)
    with pytest.raises(SystemExit, match="2"):
        bybit_mainnet_launcher.main(_link_args(source))
    assert (source.read_bytes() if source.exists() else None) == prior


@pytest.mark.skipif(os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1", reason="requires the built DSH Host")
def test_mainnet_dsh_link_provisions_signed_read_only_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = Path(__file__).resolve().parents[4]
    key = tmp_path / "vault-key"
    key.touch(mode=0o600)
    key.write_bytes(b64encode(bytes(range(32))))
    monkeypatch.setenv(KEY_FILE_ENV, str(key))
    local_env = {"PATH": os.environ["PATH"], KEY_FILE_ENV: str(key)}
    source = tmp_path / "live" / "credentials.json"
    master, slave = pty.openpty()
    with subprocess.Popen(
        [sys.executable, "-I", "-m", "quant_engine.bybit_mainnet_launcher", *_link_args(source)],
        env=local_env,
        stdin=slave,
        stdout=slave,
        stderr=slave,
    ) as worker:
        os.close(slave)
        try:
            code = _read_link_code(master)
            offer = Path("/tmp").resolve() / f"bq-oauth-{code.split('.', 1)[0]}"
            fixture = json.dumps({"link": code, "pair": _SECRETS}).encode()
            for mode in ("remote", "wrong-environment", "other-uid", "wrong-code", "valid", "replay"):
                result = subprocess.run(
                    [
                        "node",
                        "apps/dsh-plugin/test/bybit-owner-handoff-process.ts",
                        str(tmp_path),
                        mode,
                        "testnet" if mode == "wrong-environment" else "live",
                    ],
                    cwd=root,
                    env=local_env,
                    input=fixture,
                    capture_output=True,
                    timeout=8,
                    check=False,
                )
                assert result.returncode == 0, mode
                assert result.stdout == b"built_host_bybit_owner_handoff_ok\n"
                if mode == "valid":
                    assert worker.wait(timeout=4) == 0
                elif mode != "replay":
                    assert worker.poll() is None and not source.exists()
        finally:
            if worker.poll() is None:
                worker.kill()
            os.close(master)

    assert not offer.exists()
    ciphertext = source.read_bytes()
    assert source.stat().st_mode & 0o777 == 0o600
    assert json.loads(ciphertext)["format"] == "bybit-quant-secret-v1"
    assert _KEY.encode() not in ciphertext and _SECRET not in ciphertext

    transport = FixtureTransport(fixed_clock=False)

    def run_preflight(module: str, arguments: list[str], frames: list[tuple[str, bytes]]) -> None:
        assert module == "quant_engine.bybit_mainnet_bootstrap"
        assert len(frames) == 1 and frames[0][0] == "--credentials-fd"
        reader, writer = os.pipe()
        try:
            os.write(writer, frames[0][1])
        finally:
            os.close(writer)
        bybit_mainnet_bootstrap.main([*arguments, f"--credentials-fd={reader}"], transport=transport)

    monkeypatch.setattr(bybit_mainnet_launcher, "exec_with_private_frames", run_preflight)
    bybit_mainnet_launcher.main(["preflight", *_binding(source)])
    status = json.loads(capsys.readouterr().out)
    assert status["status"] == "eligible_for_reconciliation"
    assert status["order_submission_allowed"] is False
    assert transport.calls and source.read_bytes() == ciphertext
