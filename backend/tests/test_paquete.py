"""Comprueba que pytest encuentra el paquete gracias a pythonpath en pyproject.toml."""


def test_el_paquete_se_importa():
    import fincas

    assert fincas.__name__ == "fincas"
