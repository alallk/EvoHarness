def price(key, lookup):
    try:
        return lookup(key)
    except Exception:
        return None
