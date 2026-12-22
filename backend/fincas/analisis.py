"""Cruce de la finca con las parcelas del Catastro: parte común de cada una y porcentajes.

El recorte y las superficies se calculan en el plano ETRS89 / UTM del huso de la finca, el
mismo en que se mide la finca: si el Catastro la cubre entera y sin solapes, las partes suman
exactamente su superficie.
"""

from dataclasses import dataclass

import shapely
from shapely.geometry import MultiPolygon, Polygon

from fincas.catastro import Consulta
from fincas.geometria import FincaEnETRS89, a_utm, area_geodesica_m2, desde_utm

# Una parte común de menos de 1 m² no llega a 0,0001 ha, la última cifra que se publica: es
# un borde compartido o una astilla del redondeo de las coordenadas (6 decimales, unos 10 cm)
UMBRAL_ASTILLA_M2 = 1.0


@dataclass(frozen=True)
class Parte:
    """Parte de una parcela del Catastro que cae dentro de la finca."""

    refcat: str
    m2_dentro: float
    pct_finca: float  # parte común / superficie de la finca × 100
    pct_parcela: float  # parte común / superficie de la parcela entera × 100
    superficie_parcela_m2: float  # la parcela entera, según su geometría
    superficie_catastro_m2: float  # la que declara el Catastro (areaValue)
    geometria: Polygon | MultiPolygon  # la parte común, en longitud y latitud ETRS89


@dataclass(frozen=True)
class Analisis:
    superficie_m2: float  # en el plano UTM del huso de la finca
    superficie_geodesica_m2: float  # sobre el elipsoide, como comprobación
    estado: str  # de la capa del Catastro: ok, vacio o fallida
    motivo: str | None
    partes: tuple[Parte, ...]
    sin_parcela_m2: float | None  # superficie de la finca fuera de toda parcela; None si falló
    solape_m2: float | None  # superficie que cae en más de una parcela; None si falló


def analizar(finca: FincaEnETRS89, consulta: Consulta) -> Analisis:
    finca_utm = a_utm(finca.geometria, finca.huso)
    superficie = finca_utm.area
    partes: list[Parte] = []
    corregidas = 0
    for parcela in consulta.parcelas:
        parcela_utm = a_utm(parcela.geometria, finca.huso)
        if not parcela_utm.is_valid:
            # Se corrige la parcela del Catastro para poder recortarla; la finca, nunca
            parcela_utm = shapely.make_valid(parcela_utm, method="structure", keep_collapsed=False)
            corregidas += 1
        comun = _solo_superficies(shapely.intersection(finca_utm, parcela_utm))
        if comun.area < UMBRAL_ASTILLA_M2:  # no la toca, solo comparte borde o es una astilla
            continue
        partes.append(
            Parte(
                refcat=parcela.refcat,
                m2_dentro=comun.area,
                pct_finca=100 * comun.area / superficie,
                pct_parcela=100 * comun.area / parcela_utm.area,
                superficie_parcela_m2=parcela_utm.area,
                superficie_catastro_m2=parcela.superficie_catastro_m2,
                geometria=desde_utm(comun, finca.huso),
            )
        )
    motivo = consulta.motivo
    if corregidas:
        motivo = f"Se ha corregido la geometría no válida de {corregidas} parcela(s) del Catastro."
    sin_parcela = solape = None
    if consulta.estado != "fallida":
        cubierta = shapely.union_all([a_utm(p.geometria, finca.huso) for p in partes]).area if partes else 0.0
        sin_parcela = superficie - cubierta
        solape = sum(p.m2_dentro for p in partes) - cubierta
    return Analisis(
        superficie_m2=superficie,
        superficie_geodesica_m2=area_geodesica_m2(finca.geometria),
        estado=consulta.estado,
        motivo=motivo,
        partes=tuple(sorted(partes, key=lambda p: (-p.m2_dentro, p.refcat))),
        sin_parcela_m2=sin_parcela,
        solape_m2=solape,
    )


def _solo_superficies(geometria) -> Polygon | MultiPolygon:
    """La intersección puede traer líneas o puntos donde los bordes se tocan: se quitan."""
    poligonos = [
        trozo
        for parte in shapely.get_parts(geometria)
        for trozo in shapely.get_parts(parte)
        if isinstance(trozo, Polygon) and not trozo.is_empty
    ]
    if len(poligonos) == 1:
        return poligonos[0]
    return MultiPolygon(poligonos)
