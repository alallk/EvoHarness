from duration import duration

for seconds, expected in [(0, "0:00"), (59, "0:59"), (60, "1:00"), (3601, "60:01")]:
    assert duration(seconds, compact=True) == expected, "C01"
for seconds in [0, 59, 60, 3601]:
    assert duration(seconds) == f"{seconds} s", "C02"
    assert duration(seconds, False) == f"{seconds} s", "C02"
