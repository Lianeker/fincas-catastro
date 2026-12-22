"""Geometría de una finca: lectura, validación sin reparar, paso a ETRS89 y superficie.

Dentro del programa, las coordenadas geográficas van en ETRS89 (EPSG:4258) y en el orden
longitud, latitud, que es el de x, y.
"""

import functools
import math
import warnings
from dataclasses import dataclass

import shapely
from pyproj import CRS, Geod, Transformer
from pyproj.exceptions import CRSError, ProjError
from pyproj.transformer import AreaOfInterest, TransformerGroup
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, Polygon

ETRS89 = CRS.from_epsg(4258)
GRS80 = Geod(ellps="GRS80")  # el elipsoide de ETRS89

# Rectángulo en grados que contiene la península, Baleares, Canarias, Ceuta y Melilla
OESTE, SUR, ESTE, NORTE = -18.5, 27.4, 4.5, 44.0

SIN_REPARAR = (
    "No se corrige automáticamente porque cualquier arreglo cambiaría la superficie: "
    "revise el límite y vuelva a enviarlo."
)

# Razones de GEOS (shapely.is_valid_reason) en lenguaje llano
PROBLEMAS_DE_VALIDEZ = {
    "Self-intersection": "El límite de la finca se cruza consigo mismo",
    "Ring Self-intersection": "El límite de la finca se toca a sí mismo",
    "Hole lies outside shell": "Un hueco de la finca queda fuera de su límite exterior",
    "Holes are nested": "Hay un hueco dentro de otro hueco",
    "Interior is disconnected": "Los huecos parten la finca en trozos separados",
    "Nested shells": "Una parte de la finca está dentro de otra",
    "Duplicate Rings": "Hay un límite repetido",
    "Too few points in geometry component": "Un límite tiene menos de tres vértices distintos",
    "Invalid Coordinate": "Hay coordenadas que no son números válidos",
    "Ring is not closed": "Un límite no está cerrado",
}


class EntradaNoValida(ValueError):
    """La finca no se acepta; `motivos` lo explica en frases para el usuario."""

    def __init__(self, motivos: list[str]):
        self.motivos = motivos
        super().__init__(" ".join(motivos))


@dataclass(frozen=True)
class FincaEnETRS89:
    geometria: Polygon | MultiPolygon  # longitud y latitud en ETRS89
    huso: int  # huso UTM del terreno, de 28 a 31
    transformacion: str  # cómo se pasó a ETRS89
    precision_m: float | None  # precisión que declara esa transformación; None si no la declara


def preparar_finca(wkt: str | None, crs: str | None) -> FincaEnETRS89:
    """Valida la finca sin repararla y la pasa a ETRS89. Si se rechaza, da todos los motivos."""
    motivos: list[str] = []
    crs_origen = geometria = None
    try:
        crs_origen = leer_crs(crs)
    except EntradaNoValida as error:
        motivos += error.motivos
    try:
        geometria = leer_geometria(wkt)
    except EntradaNoValida as error:
        motivos += error.motivos
    if motivos:
        raise EntradaNoValida(motivos)
    return pasar_a_etrs89(geometria, crs_origen)


def leer_crs(texto: str | None) -> CRS:
    """Lee el CRS sin suponer ninguno: vale cualquier código o definición que entienda pyproj."""
    if texto is None or not texto.strip():
        raise EntradaNoValida([
            "Falta el sistema de coordenadas (CRS): sin él no se sabe dónde está la finca. "
            "Indique su código EPSG, por ejemplo EPSG:25830 o EPSG:23030."
        ])
    try:
        return CRS.from_user_input(texto.strip())
    except CRSError:
        raise EntradaNoValida([
            f"No se reconoce el sistema de coordenadas «{texto.strip()}». "
            "Indique un código EPSG, por ejemplo EPSG:25830 o EPSG:23030."
        ]) from None


def leer_geometria(wkt: str | None) -> Polygon | MultiPolygon:
    """Lee el WKT y lo rechaza si no es un polígono válido. Nunca lo repara."""
    if wkt is None or not wkt.strip():
        raise EntradaNoValida(["Falta la geometría de la finca (WKT)."])
    try:
        geometria = shapely.from_wkt(wkt)
    except GEOSException as error:
        if "closed linestring" in str(error):
            motivo = "El límite no está cerrado: el último vértice tiene que repetir el primero."
        else:
            motivo = (
                "No se puede leer la geometría: el WKT está mal escrito. "
                "Tiene que tener la forma POLYGON ((x1 y1, x2 y2, x3 y3, x1 y1))."
            )
        raise EntradaNoValida([motivo]) from None
    if geometria.geom_type not in ("Polygon", "MultiPolygon"):
        raise EntradaNoValida([
            "La geometría tiene que ser un POLYGON o un MULTIPOLYGON, "
            f"y ha llegado un {geometria.geom_type.upper()}."
        ])
    if geometria.is_empty:
        raise EntradaNoValida(["La geometría está vacía: no tiene vértices."])
    # Antes que el área: una finca cruzada en forma de pajarita puede dar área cero
    razon = shapely.is_valid_reason(geometria)  # p. ej. «Self-intersection[578150 4456150]»
    if razon != "Valid Geometry":
        raise EntradaNoValida([_explicar_validez(razon, geometria.geom_type)])
    return geometria


def _explicar_validez(razon: str, tipo: str) -> str:
    nombre, _, resto = razon.partition("[")
    if nombre == "Self-intersection" and tipo == "MultiPolygon":
        problema = "El límite de una parte se cruza consigo mismo o dos partes de la finca se solapan"
    else:
        problema = PROBLEMAS_DE_VALIDEZ.get(nombre, f"La geometría no es válida ({nombre})")
    punto = resto.rstrip("]").split()[:2]
    donde = f" cerca del punto ({punto[0]}, {punto[1]})" if len(punto) == 2 else ""
    return f"{problema}{donde}. {SIN_REPARAR}"


def pasar_a_etrs89(geometria: Polygon | MultiPolygon, crs_origen: CRS) -> FincaEnETRS89:
    """Pasa la finca a ETRS89 con la mejor transformación que no necesita rejillas."""
    oeste, sur, este, norte = _limites_en_grados(geometria, crs_origen)
    # Escrito así, un límite infinito o NaN también se rechaza
    if not (OESTE <= oeste and este <= ESTE and SUR <= sur and norte <= NORTE):
        raise EntradaNoValida([
            f"Con el sistema de coordenadas {crs_origen.to_string()} la finca no cae en España. "
            "Revise el sistema y, si las coordenadas están en grados, que vayan en el orden "
            "longitud latitud."
        ])
    transformador = _elegir_transformacion(crs_origen, AreaOfInterest(oeste, sur, este, norte))
    en_etrs89 = shapely.transform(geometria, transformador.transform, interleaved=False)
    if crs_origen.geodetic_crs.equals(ETRS89, ignore_axis_order=True):
        transformacion, precision = "Ninguna: el sistema de origen ya usa ETRS89", 0.0
    else:
        pasos = [op.name for op in transformador.operations or () if op.type_name == "Transformation"]
        transformacion = " + ".join(pasos) or transformador.description
        precision = transformador.accuracy if transformador.accuracy >= 0 else None
    return FincaEnETRS89(en_etrs89, huso_utm(en_etrs89.centroid.x), transformacion, precision)


def _limites_en_grados(geometria, crs_origen: CRS) -> tuple[float, float, float, float]:
    """Rectángulo de la finca en longitud y latitud de su propio datum, sin cambiarlo."""
    geodesico = crs_origen.geodetic_crs
    if geodesico is None:
        raise EntradaNoValida([
            f"El sistema de coordenadas {crs_origen.to_string()} no sitúa la finca sobre la Tierra. "
            "Indique otro, por ejemplo EPSG:25830."
        ])
    try:
        a_grados = Transformer.from_crs(crs_origen, geodesico, always_xy=True)
        return a_grados.transform_bounds(*geometria.bounds)
    except ProjError:
        return (math.nan,) * 4


def _elegir_transformacion(crs_origen: CRS, zona: AreaOfInterest) -> Transformer:
    """La transformación a ETRS89 más precisa para la zona entre las que no usan rejillas.

    Las que usan rejillas se descartan aunque estén instaladas, para que el resultado sea el
    mismo en cualquier máquina. Sin allow_ballpark=False, pyproj podría ofrecer una que no
    cambia de datum y dejar la finca a cientos de metros sin avisar.
    """
    try:
        with warnings.catch_warnings():
            # pyproj avisa cuando la más precisa necesita una rejilla que no está: es lo esperado
            warnings.simplefilter("ignore", UserWarning)
            grupo = TransformerGroup(
                crs_origen, ETRS89, always_xy=True, allow_ballpark=False, area_of_interest=zona
            )
        candidatas = grupo.transformers  # de más a menos adecuada
    except ProjError:
        candidatas = []
    for transformador in candidatas:
        usa_rejillas = "grids=" in transformador.definition or any(
            op.grids for op in transformador.operations or ()
        )
        if not usa_rejillas:
            return transformador
    raise EntradaNoValida([
        f"No hay una transformación precisa conocida del sistema {crs_origen.to_string()} a ETRS89, "
        "el sistema del Catastro. Indique las coordenadas en otro sistema, por ejemplo EPSG:25830."
    ])


def huso_utm(longitud: float) -> int:
    """Huso UTM de una longitud, limitado a los de España (28 a 31)."""
    huso = math.floor((longitud + 180) / 6) + 1
    # Al oeste de 18° W (parte de El Hierro) saldría el 27: se usa el 28, como en el resto de Canarias
    return min(max(huso, 28), 31)


def area_geodesica_m2(geometria: Polygon | MultiPolygon) -> float:
    """Superficie sobre el elipsoide GRS80. Espera longitud y latitud en ETRS89."""
    # pyproj suma el área con signo de cada anillo: los exteriores tienen que ir en sentido
    # antihorario y los huecos en horario para que los huecos resten
    area, _perimetro = GRS80.geometry_area_perimeter(shapely.orient_polygons(geometria))
    return area


def area_utm_m2(geometria: Polygon | MultiPolygon, huso: int) -> float:
    """Superficie en el plano ETRS89 / UTM del huso (EPSG:25828 a 25831)."""
    return a_utm(geometria, huso).area


def a_utm(geometria, huso: int):
    """De longitud y latitud en ETRS89 a metros en ETRS89 / UTM del huso."""
    return shapely.transform(geometria, _conversion(4258, 25800 + huso).transform, interleaved=False)


def desde_utm(geometria, huso: int):
    """De metros en ETRS89 / UTM del huso a longitud y latitud en ETRS89."""
    return shapely.transform(geometria, _conversion(25800 + huso, 4258).transform, interleaved=False)


@functools.cache
def _conversion(origen: int, destino: int) -> Transformer:
    # Entre ETRS89 y su UTM no cambia el datum: es una conversión exacta
    return Transformer.from_crs(CRS.from_epsg(origen), CRS.from_epsg(destino), always_xy=True)
