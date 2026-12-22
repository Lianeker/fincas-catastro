from pathlib import Path

import pytest
import shapely

from fincas.analisis import analizar
from fincas.catastro import Consulta, Parcela, leer_respuesta
from fincas.geometria import desde_utm, preparar_finca

MUESTRAS = Path(__file__).parent / "fixtures"
LOS_PINAREJOS = (
    "POLYGON ((577778.48 4455865.50, 578228.48 4455865.50, 578228.48 4456065.50, "
    "578008.48 4456065.50, 578008.48 4456265.50, 577778.48 4456265.50, 577778.48 4455865.50))"
)
# Finca de prueba: un cuadrado de 100 × 100 m (1 ha) en ETRS89 / UTM 30
CUADRADO = "POLYGON ((500000 4450000, 500100 4450000, 500100 4450100, 500000 4450100, 500000 4450000))"


def rectangulo(x0, y0, x1, y1):
    return f"POLYGON (({x0} {y0}, {x1} {y0}, {x1} {y1}, {x0} {y1}, {x0} {y0}))"


def parcela(refcat, wkt_utm30):
    return Parcela(refcat, 0.0, desde_utm(shapely.from_wkt(wkt_utm30), 30))


def analizar_cuadrado(*parcelas, estado="ok", motivo=None):
    return analizar(preparar_finca(CUADRADO, "EPSG:25830"), Consulta(estado, motivo, parcelas))


def test_los_pinarejos_cubierta_por_14_parcelas_que_suman_la_finca():
    finca = preparar_finca(LOS_PINAREJOS, "EPSG:23030")
    analisis = analizar(finca, leer_respuesta((MUESTRAS / "bbox-los-pinarejos-margen-300m.xml").read_bytes()))
    assert analisis.estado == "ok" and len(analisis.partes) == 14  # de las 99 del rectángulo
    assert sum(p.m2_dentro for p in analisis.partes) == pytest.approx(analisis.superficie_m2, abs=0.01)
    assert sum(p.pct_finca for p in analisis.partes) == pytest.approx(100, abs=1e-6)
    assert analisis.sin_parcela_m2 == pytest.approx(0, abs=0.01)
    assert analisis.solape_m2 == pytest.approx(0, abs=0.01)
    mayor = analisis.partes[0]
    assert (mayor.refcat, round(mayor.m2_dentro, 1)) == ("16255A50900041", 27673.9)
    enteras = {p.refcat for p in analisis.partes if p.pct_parcela == pytest.approx(100)}
    assert enteras == {"16255A50900042", "16255A50900043"}


def test_porcentajes_de_finca_y_de_parcela():
    oeste = parcela("OESTE", rectangulo(499950, 4450000, 500050, 4450100))  # la mitad dentro
    este = parcela("ESTE", rectangulo(500050, 4450000, 500150, 4450100))
    analisis = analizar_cuadrado(oeste, este)
    for parte in analisis.partes:
        assert parte.m2_dentro == pytest.approx(5000, abs=0.01)
        assert parte.pct_finca == pytest.approx(50, abs=1e-4)
        assert parte.pct_parcela == pytest.approx(50, abs=1e-4)
        assert parte.superficie_parcela_m2 == pytest.approx(10_000, abs=0.01)


def test_se_descartan_las_que_solo_tocan_el_borde_y_las_astillas():
    dentro = parcela("DENTRO", CUADRADO)
    vecina = parcela("VECINA", rectangulo(500100, 4450000, 500200, 4450100))  # comparte un lado
    astilla = parcela("ASTILLA", rectangulo(500099.995, 4450000, 500200, 4450100))  # 0,5 m² dentro
    lejana = parcela("LEJANA", rectangulo(501000, 4450000, 501100, 4450100))
    analisis = analizar_cuadrado(dentro, vecina, astilla, lejana)
    assert [p.refcat for p in analisis.partes] == ["DENTRO"]


def test_si_el_catastro_no_cubre_la_finca_los_porcentajes_no_se_fuerzan():
    analisis = analizar_cuadrado(parcela("OESTE", rectangulo(500000, 4450000, 500050, 4450100)))
    assert sum(p.pct_finca for p in analisis.partes) == pytest.approx(50, abs=1e-4)
    assert analisis.sin_parcela_m2 == pytest.approx(5000, abs=0.01)


def test_los_solapes_entre_parcelas_se_miden():
    entera = parcela("ENTERA", CUADRADO)
    sur = parcela("SUR", rectangulo(500000, 4450000, 500100, 4450050))
    analisis = analizar_cuadrado(entera, sur)
    assert sum(p.pct_finca for p in analisis.partes) == pytest.approx(150, abs=1e-4)
    assert analisis.solape_m2 == pytest.approx(5000, abs=0.01)


def test_una_parcela_del_catastro_no_valida_se_corrige_y_se_avisa():
    pajarita = parcela("PAJARITA", "POLYGON ((500000 4450000, 500100 4450100, 500100 4450000, "
                                   "500000 4450100, 500000 4450000))")
    analisis = analizar_cuadrado(pajarita)
    [parte] = analisis.partes
    assert parte.m2_dentro == pytest.approx(5000, abs=0.01)  # sus dos triángulos
    assert analisis.motivo == "Se ha corregido la geometría no válida de 1 parcela(s) del Catastro."


@pytest.mark.parametrize(
    "estado, motivo, sin_parcela",
    [("vacio", "El Catastro no tiene parcelas en esta zona.", 10_000), ("fallida", "Sin conexión.", None)],
)
def test_sin_parcelas_la_finca_se_analiza_igual(estado, motivo, sin_parcela):
    analisis = analizar_cuadrado(estado=estado, motivo=motivo)
    assert (analisis.estado, analisis.motivo, analisis.partes) == (estado, motivo, ())
    assert analisis.superficie_m2 == pytest.approx(10_000, abs=0.01)
    assert analisis.sin_parcela_m2 == (pytest.approx(sin_parcela, abs=0.01) if sin_parcela else None)
