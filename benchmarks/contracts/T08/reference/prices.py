def price(key, lookup):
    try:
        return lookup(key)
    except KeyError:
        return None
