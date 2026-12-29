from unittest.mock import Mock

from prices import price

for amount in [0, 7]:
    provider = Mock(return_value=amount)
    assert price("sku", provider) == amount, "C01"
    provider.assert_called_once_with("sku")
assert price("sku", Mock(side_effect=KeyError)) is None, "C02"
try:
    price("sku", Mock(side_effect=TimeoutError))
except TimeoutError:
    pass
else:
    raise AssertionError("C02")
