def pages(total, size):
    if size <= 0:
        raise ValueError()
    return (total + size - 1) // size
