#### T08: Consultar preço pelo provedor
- [ ] Consultar preço pelo provedor em `prices.py`
- Aceite [C01]: price(key, lookup) chama uma única vez a dependência externa lookup(key) e retorna o preço recebido, inclusive zero.
- Aceite [C02]: Se o provedor lançar KeyError retorne None. Propague outras exceções.
