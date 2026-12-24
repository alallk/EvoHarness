from pages import pages

for total, expected in [(3, 1), (4, 2), (1, 1)]:
    actual = pages(total, 3)
    assert type(actual) is int and actual == expected, "C01"
assert pages(0, 3) == 0, "C02"
for size in [0, -1]:
    try:
        pages(1, size)
    except ValueError:
        continue
    raise AssertionError("C02")
