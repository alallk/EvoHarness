from greeting import greet

assert greet("Ana", prefix="Oi") == "Oi, Ana", "C01"
try:
    greet("Ana", "Oi")
except TypeError:
    pass
else:
    raise AssertionError("C01")
assert greet("Ana") == "Olá, Ana", "C02"
assert greet("Ana", prefix="") == ", Ana", "C02"
