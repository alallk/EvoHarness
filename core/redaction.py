"""Mascaramento de valores sensíveis antes de apresentar ou persistir diagnósticos."""

import os
import re


_SENSITIVE_NAME = re.compile(r"(?i)(?:TOKEN|PASSWORD|PASSWD|SECRET|API_?KEY|PRIVATE_?KEY|CREDENTIAL)")
_ASSIGNMENT = re.compile(
    r"""(?i)\b([\w.-]*(?:token|password|passwd|secret|api[_-]?key|private[_-]?key)[\w.-]*['"]?\s*[:=]\s*)"""
    r"""(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;}]+)"""
)
_AUTH = re.compile(r"(?i)(\b(?:Bearer|Basic)\s+)[A-Za-z0-9+/_=.~-]{8,}")
_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")


def redact(text: str) -> str:
    values = {
        value for name, value in os.environ.items()
        if len(value) >= 4 and _SENSITIVE_NAME.search(name)
    }
    for value in sorted(values, key=len, reverse=True):
        text = text.replace(value, "[redigido]")
    text = _KEY.sub("[chave privada redigida]", text)
    text = _AUTH.sub(r"\1[redigido]", text)
    return _ASSIGNMENT.sub(r"\1[redigido]", text)


def redact_fields(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: redact_fields(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_fields(item) for item in value]
    return value
