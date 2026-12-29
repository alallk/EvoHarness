"""Language selection for user-facing CLI messages."""

from contextvars import ContextVar


DEFAULT_LOCALE = "pt-BR"
user_locale: ContextVar[str] = ContextVar("user_locale", default=DEFAULT_LOCALE)


def select_locale(value: object) -> str:
    if value not in ("pt-BR", "en"):
        raise ValueError("locale deve ser pt-BR ou en. / locale must be pt-BR or en.")
    return str(value)


def tr(pt: str, en: str) -> str:
    return en if user_locale.get() == "en" else pt


def response_language() -> str:
    return tr("Brazilian Portuguese", "English")


def execution_status(status: str, reason: str, location: str, evidence: str, action: str) -> str:
    return "\n".join((
        tr(f"Estado: {status}", f"Status: {status}"),
        tr(f"Causa / Resumo: {reason}", f"Reason / Summary: {reason}"),
        tr(f"Branch / Arquivos: {location}", f"Branch / Files: {location}"),
        tr(f"Evidências / Pendências: {evidence}", f"Evidence / Pending: {evidence}"),
        tr(f"Próxima ação: {action}", f"Next action: {action}"),
    ))


LANGUAGE_NAMES = {"en": "English", "pt-BR": "Brazilian Portuguese", "project": "project conventions"}
LANGUAGE_DEFAULTS = {"working": "en", "documentation": "pt-BR", "code": "project"}


def agent_languages(value: dict) -> dict[str, str]:
    if not isinstance(value, dict) or value.keys() - LANGUAGE_DEFAULTS.keys():
        raise ValueError("agent_language: working, documentation, code")
    result = {**LANGUAGE_DEFAULTS, **value}
    for key, choice in result.items():
        allowed = ("en", "pt-BR") if key == "working" else tuple(LANGUAGE_NAMES)
        if choice not in allowed:
            raise ValueError(f"agent_language.{key}: {', '.join(allowed)}")
    return result


def language_instruction(value, *, writing=False):
    policy = agent_languages(value)
    text = (f"Working language: {LANGUAGE_NAMES[policy['working']]}. "
            f"Write user-facing explanations in {response_language()}. "
            "Never translate specified symbols, filenames, JSON keys, literals or test names. "
            "Copy identifiers exactly, including accents and case.")
    if writing:
        text += (f" Documentation and comments: {LANGUAGE_NAMES[policy['documentation']]}. "
                 f"New identifiers without a specified name: {LANGUAGE_NAMES[policy['code']]}.")
    return text + "\n"
