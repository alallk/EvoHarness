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
