"""Identificadores explícitos do runner, sem inferir a origem da falha."""
import re


_CODE = re.compile(r"""(?m)^[ \t]*(?:code|error_code)[ \t]*[:=][ \t]*['"]?([A-Z][A-Z0-9_]{3,80})['"]?[ \t]*\r?$""")


def diagnostic_codes(output):
    codes = set(_CODE.findall(output or ""))
    return tuple(sorted(codes - {"ERR_ASSERTION", "ASSERTION_ERROR", "ERROR", "FAILURE"}))
