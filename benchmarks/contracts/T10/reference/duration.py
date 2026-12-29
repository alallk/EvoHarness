def duration(seconds, compact=False):
    if compact:
        return f"{seconds // 60}:{seconds % 60:02d}"
    return f"{seconds} s"
