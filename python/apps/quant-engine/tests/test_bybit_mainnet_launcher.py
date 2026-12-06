"""Exercise the Mainnet launcher's FIFO boundary without connecting to Bybit."""

import json
import os
import stat
from base64 import b64encode
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Never

import pytest
from quant_engine import bybit_mainnet_launcher, bybit_private_frame
from quant_engine.credential_encryption import seal_document
from quant_engine.credential_key_store import KEY_FILE_ENV
from test_bybit_mainnet_preflight import _KEY, _PROFILE, _SECRET


class _ExecIntercepted(Exception):
    pass


def _credential_source(path: Path, environment: str = "live") -> Path:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
        json.dump({"env": environment, "apiKey": _KEY, "apiSecret": _SECRET.decode("ascii")}, handle)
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


@pytest.mark.parametrize("command", ["preflight", "start"])
@pytest.mark.parametrize("oauth", [False, True], ids=["legacy", "oauth"])
def test_mainnet_launch_transfers_credentials_and_policy_through_distinct_fifos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, oauth: bool
) -> None:
    source = (
        _oauth_source(tmp_path, monkeypatch, _PROFILE.expected_uid)
        if oauth
        else _credential_source(tmp_path / "credentials.json")
    )
    args = [command, *_binding(source)]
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
                "--proposal-capability-socket",
                str(tmp_path / "proposal.sock"),
            ]
        )

    def inspect_exec(_path: str, argv: Sequence[str], env: Mapping[str, str]) -> Never:
        module = "bybit_mainnet_owner" if command == "start" else "bybit_mainnet_bootstrap"
        assert argv[1:4] == ["-I", "-m", f"quant_engine.{module}"]
        assert "--symbol=BTCUSDT" in argv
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
