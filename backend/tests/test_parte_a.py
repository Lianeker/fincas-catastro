import json
from pathlib import Path

import httpx
import pytest

from fincas import parte_a

MUESTRAS = Path(__file__).parent / "fixtures"


def catastro_con_muestras():
    """Responde con las muestras guardadas: el rectángulo de Los Pinarejos o la parcela pedida."""

    def responder(peticion):
        refcat = peticion.url.params.get("refcat")
        nombre = f"getparcel-{refcat}.xml" if refcat else "bbox-los-pinarejos-margen-300m.xml"
        return httpx.Response(200, content=(MUESTRAS / nombre).read_bytes())

    return httpx.Client(transport=httpx.MockTransport(responder))


def test_formato_resultados(tmp_path, capsys):
    salida = tmp_path / "resultados.json"
    assert parte_a.main(["--salida", str(salida)], cliente=catastro_con_muestras()) == 0
    datos = json.loads(salida.read_text(encoding="utf-8"))
    assert list(datos) == ["superficie_ha", "parcelas", "otras_parcelas", "finca_dudosa"]
    assert datos["superficie_ha"] == 13.6
    assert len(datos["parcelas"]) == 14
    assert all(list(p) == ["refcat", "ha_dentro", "pct_finca", "pct_parcela"] for p in datos["parcelas"])
    assert datos["parcelas"][0] == {
        "refcat": "16255A50900041", "ha_dentro": 2.7674, "pct_finca": 20.35, "pct_parcela": 56.31
    }
    assert sum(p["ha_dentro"] for p in datos["parcelas"]) == pytest.approx(13.6, abs=0.0007)
    assert datos["otras_parcelas"] == {
        "27023A14100219": {"superficie_calculada_m2": 18412.7, "superficie_catastro_m2": 18409.0},
        "38043A01700438": {"superficie_calculada_m2": 1944105.3, "superficie_catastro_m2": 1944084.0},
    }
    dudosa = datos["finca_dudosa"]
    assert list(dudosa) == ["aceptada", "superficie_ha", "motivo"]
    assert (dudosa["aceptada"], dudosa["superficie_ha"]) == (False, None)
    assert "Falta el sistema de coordenadas" in dudosa["motivo"]
    assert "se cruza consigo mismo" in dudosa["motivo"]
    assert "ED50 to ETRS89 (7)" in capsys.readouterr().out


def test_reproduce_resultados_json(tmp_path):
    # Muestras del mismo día que resultados.json: detecta cambios por versión de Python o de PROJ.
    salida = tmp_path / "resultados.json"
    assert parte_a.main(["--salida", str(salida)], cliente=catastro_con_muestras()) == 0
    del_repositorio = json.loads(parte_a.SALIDA_POR_DEFECTO.read_text(encoding="utf-8"))
    assert json.loads(salida.read_text(encoding="utf-8")) == del_repositorio


def test_catastro_caido(tmp_path, capsys):
    salida = tmp_path / "resultados.json"
    caido = httpx.Client(transport=httpx.MockTransport(lambda peticion: httpx.Response(503)))
    assert parte_a.main(["--salida", str(salida)], cliente=caido) == 1
    assert not salida.exists()
    assert "HTTP 503" in capsys.readouterr().err
