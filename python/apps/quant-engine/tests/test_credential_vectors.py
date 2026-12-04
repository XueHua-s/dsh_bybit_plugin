"""Shared public TS/Python AES-GCM vectors, never an operational key or nonce."""

import base64
import json
from pathlib import Path
from typing import cast

import pytest
from quant_engine import credential_encryption as codec
from quant_engine.credential_key_store import KEY_FILE_ENV

_FIXTURE = Path(__file__).resolve().parents[4] / "apps/dsh-plugin/test/fixtures/credential-envelope-v1.json"


@pytest.mark.parametrize("index", [0, 1])
def test_shared_ts_ciphertext_opens_and_python_seal_is_byte_identical(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index: int
) -> None:
    fixture = json.loads(_FIXTURE.read_text())
    mount = tmp_path / "secret-mount" / "key"
    mount.parent.mkdir(mode=0o700)
    mount.write_bytes(base64.b64encode(bytes(fixture["key_bytes"])))
    mount.chmod(0o600)
    monkeypatch.setenv(KEY_FILE_ENV, str(mount))
    target = tmp_path / "records" / "credential.json"
    case = fixture["cases"][index]
    envelope = case["envelope"]
    purpose = cast(codec.SecretPurpose, envelope["purpose"])
    environment = cast(codec.SecretEnvironment, envelope["environment"])
    context = str(envelope["context"])
    assert (
        codec.open_document(
            json.dumps(envelope).encode(),
            purpose=purpose,
            environment=environment,
            context=context,
            storage_path=target,
        )
        == case["payload"]
    )

    def public_nonce(length: int) -> bytes:
        assert length == 12
        return bytes(fixture["nonce_bytes"])

    monkeypatch.setattr(codec.secrets, "token_bytes", public_nonce)
    generated = codec.seal_document(
        case["payload"], purpose=purpose, environment=environment, context=context, storage_path=target
    )
    assert json.loads(generated) == envelope
    with pytest.raises(ValueError):
        codec.open_document(generated, purpose=purpose, environment="live", context=context, storage_path=target)
