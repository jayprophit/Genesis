"""Shared source attestation and safety assertions; effective under Python -O."""
from contextlib import contextmanager
from unittest.mock import patch
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]
CHECKPOINT = json.loads((HERE / 'checkpoint.json').read_text(encoding='utf-8'))
if CHECKPOINT.get('version') != 1 or CHECKPOINT.get('source') != 'genesis_model/tools.py':
    raise RuntimeError('Unsupported reviewed checkpoint manifest')
EXPECTED_SHA = CHECKPOINT.get('source_git_blob_sha', '')
if re.fullmatch(r'[0-9a-f]{40}', EXPECTED_SHA) is None:
    raise RuntimeError('Invalid reviewed source hash')
SOURCE = REPOSITORY / CHECKPOINT['source']
ENFORCE_CHECKPOINT = True


def require(condition, message='security test invariant failed'):
    if not condition:
        raise AssertionError(message)


def source_identity(raw=None):
    if raw is None:
        raw = SOURCE.read_bytes()
    return {
        'git_blob_sha': hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest(),
        'sha256': hashlib.sha256(raw).hexdigest(),
    }


def check_checkpoint(raw=None):
    identity = source_identity(raw)
    if ENFORCE_CHECKPOINT:
        require(identity['git_blob_sha'] == EXPECTED_SHA, 'Source differs from reviewed checkpoint')
        require(identity['sha256'] == CHECKPOINT['source_sha256'], 'Source SHA-256 differs from reviewed checkpoint')
    return identity


@contextmanager
def track_resolution(tool_module):
    """Distinguish stdlib canonicalization from post-confinement handler stat.

    Older pathlib implementations call Path.stat inside resolve. Their resolver
    operations are not the handler metadata access tested by scoped faults.
    """
    phase = {'depth': 0}
    original = tool_module.ToolContext.resolve
    def resolving(context, relative):
        phase['depth'] += 1
        try:
            return original(context, relative)
        finally:
            phase['depth'] -= 1
    with patch.object(tool_module.ToolContext, 'resolve', resolving):
        yield phase
