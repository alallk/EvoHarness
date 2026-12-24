"""Evidência estrutural do planejamento. Texto arbitrário não sai do validador."""
from hashlib import sha256
import json
import re


class PlanError(ValueError):
    def __init__(self, field: str, message: str):
        self.field = field
        super().__init__(message)


_FIELDS = {"atomic", "shared", "units", "deliveries", "row", "name", "target", "kind", "availability"}
_ENUMS = {
    "kind": {"type", "value", "both", "unknown", "interface", "enum", "class", "function", "alias"},
    "availability": {"new", "existing", "unknown"},
}
_SAMPLE_LIMIT = 384


def rejection_evidence(plan: dict | None, output: str, error: PlanError) -> dict:
    """Copiar só campos conhecidos e valores de domínio fechado antes de limitar a amostra."""
    truncated = False

    def shape(value, key="", depth=0):
        nonlocal truncated
        if depth > 5:
            truncated = True
            return "…"
        if isinstance(value, dict):
            if len(value) > 10:
                truncated = True
            return {k if k in _FIELDS else "?": shape(value[k], k, depth + 1)
                    for k in list(value)[:10]}
        if isinstance(value, list):
            if len(value) > 5:
                truncated = True
            return [shape(v, key, depth + 1) for v in value[:5]]
        if value is None or isinstance(value, bool):
            return value
        if type(value) is int and key in ("row", "units", "shared") and 0 <= value <= 9999:
            return value
        if isinstance(value, str) and value in _ENUMS.get(key, ()):
            return value
        return "[redigido]"

    if plan is None:
        # Até chaves e valores sem aspas podem conter segredos em JSON incompleto.
        sample = re.sub(r'[^{}\[\]:,"]+', "?", output.strip()) or "[empty]"
    else:
        sample = json.dumps(shape(plan), ensure_ascii=False, separators=(",", ":"))
    return {"field": error.field, "reason": str(error), "sample": sample[:_SAMPLE_LIMIT],
            "truncated": truncated or len(sample) > _SAMPLE_LIMIT}


class PlanningCycles:
    """Memória local de uma única fase. Nunca persiste o conteúdo usado na comparação."""
    _repetitions = 3
    _max_period = 4

    def __init__(self):
        self.history: list[tuple[str, str, str, bytes]] = []

    def observe(self, tree: str, plan: dict | None, output: str, error: PlanError) -> dict | None:
        text = json.dumps(plan, sort_keys=True, separators=(",", ":")) if plan is not None else output.strip()
        signature = sha256(text.encode("utf8", errors="replace")).digest()
        self.history.append((tree, error.field, str(error), signature))
        del self.history[:-self._max_period * self._repetitions]
        for period in range(1, self._max_period + 1):
            size = period * self._repetitions
            if len(self.history) >= size and self.history[-size:] == self.history[-period:] * self._repetitions:
                return {"period": period, "repetitions": self._repetitions}
        return None
