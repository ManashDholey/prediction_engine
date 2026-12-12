"""Serialize once and verify the exact bytes passed to the deserializer."""

import hashlib
import hmac
import io
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib


def save_artifact(path, model):
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / "model.joblib"
        with temporary.open("w+b") as stream:
            joblib.dump(model, stream)
            stream.flush()
            stream.seek(0)
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        os.replace(temporary, path)
        return digest


def verified_bytes(path, expected):
    if not isinstance(expected, str) or len(expected) != 64:
        raise ValueError("Missing model integrity record; retraining required")
    data = path.read_bytes()
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected):
        raise ValueError("Model integrity check failed")
    return io.BytesIO(data)


# The standalone service has no SQL registry. Bind its manifest to the model ID
# and an independent secret. Without a configured key it is process-local.
_local_key = secrets.token_bytes(32)


def signature(path, digest):
    key = os.environ.get("MODEL_SIGNING_KEY")
    if key is not None and len(key) < 32:
        raise ValueError("MODEL_SIGNING_KEY must contain at least 32 characters")
    return hmac.digest(
        key.encode() if key else _local_key, f"{path.name}:{digest}".encode(), "sha256"
    ).hex()


def save_standalone(path, artifact):
    digest = save_artifact(path, artifact)
    path.with_suffix(".signature").write_text(
        f"{digest}:{signature(path, digest)}", encoding="ascii"
    )


def load_standalone(path):
    manifest = path.with_suffix(".signature")
    if not manifest.is_file():
        raise ValueError("Missing model signature; retraining required")
    digest, _, tag = manifest.read_text(encoding="ascii").partition(":")
    if not hmac.compare_digest(tag, signature(path, digest)):
        raise ValueError("Invalid model signature")
    return joblib.load(verified_bytes(path, digest))
