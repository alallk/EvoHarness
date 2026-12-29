from capacity import allowed

for n in [1, 4, 8]:
    assert allowed(n) is True, "C01"
for n in [-1, 0, 9]:
    assert allowed(n) is False, "C02"
