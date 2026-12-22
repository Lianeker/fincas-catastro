import math

import pytest
import shapely
from pyproj import CRS, Proj, Transformer
from shapely.geometry import MultiPolygon, Polygon

from fincas.geometria import (
    EntradaNoValida,
    area_geodesica_m2,
    area_utm_m2,
    huso_utm,
    preparar_finca,
)

# Datos del enunciado, en ED50 / UTM 30 (EPSG:23030)
LOS_PINAREJOS = (
    "POLYGON ((577778.48 4455865.50, 578228.48 4455865.50, 578228.48 4456065.50, "
    "578008.48 4456065.50, 578008.48 4456265.50, 577778.48 4456265.50, 577778.48 4455865.50))"
)
FINCA_DUDOSA = "POLYGON ((578000 4456000, 578300 4456300, 578300 4456000, 578000 4456300, 578000 4456000))"


def desde_etrs89(geometria, crs):
    transformador = Transformer.from_crs(4258, crs, always_xy=True)
    return shapely.transform(geometria, transformador.transform, interleaved=False)


def motivos_de_rechazo(wkt, crs):
    with pytest.raises(EntradaNoValida) as error:
        preparar_finca(wkt, crs)
    return error.value.motivos


def test_los_pinarejos_pasa_a_etrs89_con_la_transformacion_7():
    finca = preparar_finca(LOS_PINAREJOS, "EPSG:23030")
    assert finca.transformacion == "ED50 to ETRS89 (7)"
    assert finca.precision_m == 1.5
    assert finca.huso == 30
    # La finca se trazó en ETRS89 / UTM 30 con coordenadas enteras: con la (7) vuelven a serlo
    vertices = list(desde_etrs89(finca.geometria, "EPSG:25830").exterior.coords)
    assert vertices[0] == pytest.approx((577669, 4455657), abs=0.01)
    assert all(abs(c - round(c)) < 0.01 for vertice in vertices for c in vertice)


def test_sin_cambiar_de_datum_la_finca_quedaria_a_235_m():
    finca = preparar_finca(LOS_PINAREJOS, "EPSG:23030")
    x, y = desde_etrs89(finca.geometria, "EPSG:25830").exterior.coords[0]
    assert math.dist((x, y), (577778.48, 4455865.50)) == pytest.approx(235.5, abs=0.1)


def test_superficie_de_los_pinarejos_en_utm_y_geodesica():
    finca = preparar_finca(LOS_PINAREJOS, "EPSG:23030")
    utm = area_utm_m2(finca.geometria, finca.huso)
    geodesica = area_geodesica_m2(finca.geometria)
    assert utm == pytest.approx(450 * 200 + 230 * 200, abs=1)
    # Difieren en el factor de escala de la UTM para superficies en la finca (k² ≈ 0,99935)
    centro = finca.geometria.centroid
    k2 = Proj(CRS.from_epsg(25830)).get_factors(centro.x, centro.y).areal_scale
    assert geodesica * k2 == pytest.approx(utm, rel=1e-6)


@pytest.mark.parametrize(
    "crs, transformacion",
    [
        ("EPSG:25830", "Ninguna: el sistema de origen ya usa ETRS89"),
        ("EPSG:4258", "Ninguna: el sistema de origen ya usa ETRS89"),
        ("EPSG:4326", "Inverse of ETRS89 to WGS 84 (1)"),
    ],
)
def test_la_misma_finca_en_otros_sistemas_da_la_misma_superficie(crs, transformacion):
    en_etrs89 = preparar_finca(LOS_PINAREJOS, "EPSG:23030").geometria
    wkt = shapely.to_wkt(desde_etrs89(en_etrs89, crs), rounding_precision=-1)
    finca = preparar_finca(wkt, crs)
    assert finca.transformacion == transformacion
    assert area_utm_m2(finca.geometria, finca.huso) == pytest.approx(136_000, abs=1)


def test_finca_dudosa_se_rechaza_por_dos_motivos():
    sin_crs, cruzada = motivos_de_rechazo(FINCA_DUDOSA, None)
    assert sin_crs.startswith("Falta el sistema de coordenadas")
    assert "se cruza consigo mismo cerca del punto (578150, 4456150)" in cruzada


@pytest.mark.parametrize("crs", [None, "", "   "])
def test_sin_crs_se_rechaza_sin_suponer_ninguno(crs):
    [motivo] = motivos_de_rechazo(LOS_PINAREJOS, crs)
    assert motivo.startswith("Falta el sistema de coordenadas")


def test_crs_desconocido_se_rechaza():
    [motivo] = motivos_de_rechazo(LOS_PINAREJOS, "EPSG:99999")
    assert "No se reconoce el sistema de coordenadas «EPSG:99999»" in motivo


@pytest.mark.parametrize(
    "wkt, esperado",
    [
        ("", "Falta la geometría"),
        ("POLYGON ((0 0, 1 0", "No se puede leer la geometría"),
        ("POLYGON ((0 0, 100 0, 100 100, 0 50))", "no está cerrado"),
        ("LINESTRING (0 0, 100 0)", "ha llegado un LINESTRING"),
        ("POLYGON EMPTY", "está vacía"),
        ("POLYGON ((0 0, 100 100, 200 200, 0 0))", "se cruza consigo mismo"),  # superficie cero
        ("POLYGON ((0 0, 100 0, 100 100, 0 100, 0 0), (200 200, 300 200, 300 300, 200 200))", "queda fuera"),
        ("MULTIPOLYGON (((0 0, 200 0, 200 200, 0 200, 0 0)), ((100 100, 300 100, 300 300, 100 300, 100 100)))",
         "se solapan"),
    ],
)
def test_geometrias_no_validas_se_rechazan_sin_repararlas(wkt, esperado):
    [motivo] = motivos_de_rechazo(wkt, "EPSG:25830")
    assert esperado in motivo


def test_sin_transformacion_conocida_se_rechaza_en_vez_de_usar_ballpark():
    # UTM sobre el elipsoide de ED50 pero sin datum: pyproj solo tendría una Ballpark
    [motivo] = motivos_de_rechazo(LOS_PINAREJOS, "+proj=utm +zone=30 +ellps=intl +units=m +no_defs")
    assert motivo.startswith("No hay una transformación precisa conocida")


def test_latitud_y_longitud_al_reves_se_rechaza():
    wkt = "POLYGON ((40.25 -2.09, 40.25 -2.08, 40.26 -2.08, 40.25 -2.09))"
    [motivo] = motivos_de_rechazo(wkt, "EPSG:4258")
    assert "no cae en España" in motivo


@pytest.mark.parametrize("longitud, huso", [(-18.1, 28), (-16.5, 28), (-7.62, 29), (-2.08, 30), (2.17, 31)])
def test_huso_utm_segun_la_longitud(longitud, huso):
    assert huso_utm(longitud) == huso


def test_los_huecos_restan_aunque_giren_en_el_mismo_sentido_que_el_exterior():
    exterior = [(-2.09, 40.24), (-2.08, 40.24), (-2.08, 40.25), (-2.09, 40.25)]  # antihorario
    hueco = [(-2.087, 40.243), (-2.083, 40.243), (-2.083, 40.247), (-2.087, 40.247)]  # también
    for area in (area_geodesica_m2, lambda g: area_utm_m2(g, 30)):
        con_hueco = area(Polygon(exterior, [hueco]))
        assert con_hueco == pytest.approx(area(Polygon(exterior)) - area(Polygon(hueco)))


def test_un_multipolygon_suma_sus_partes():
    a = Polygon([(577000, 4455000), (577100, 4455000), (577100, 4455100), (577000, 4455100)])
    b = Polygon([(578000, 4455000), (578100, 4455000), (578100, 4455100), (578000, 4455100)])
    finca = preparar_finca(MultiPolygon([a, b]).wkt, "EPSG:25830")
    assert area_utm_m2(finca.geometria, finca.huso) == pytest.approx(20_000, abs=0.01)
