"""Observação de pedidos concluídos, sem guardar caminhos ou conteúdo."""


def summarize(events):
    reads = edits = 0
    window = []
    repeated = repeating = False
    for action, key in events:
        edits += action == "edit"
        reads += action == "read"
        window = (window + [key])[-9:] if action == "read" and key else []
        repeating = any(
            len(window) >= length and window[-length:] == window[-period:] * (length // period)
            for period, length in ((1, 6), (2, 6), (3, 9))
        )
        repeated |= repeating
    return dict(reads=reads, edits=edits, repetition=repeated, repeating=repeating)


def recovery_hint(activity, exit_code):
    if activity.get("repeating"):
        return ("The last call ended with repeated identical requests. Use the evidence already "
                "available, try a different check or report the specific blocker. ")
    if exit_code == 124 and activity.get("reads", 0) >= 12 and not activity.get("edits"):
        return ("The last call timed out after extensive inspection without a completed edit. "
                "Focus on the failing criterion and its nearest relevant evidence. ")
    return ""
