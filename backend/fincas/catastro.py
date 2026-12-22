"""Cliente del WFS de parcelas del Catastro (INSPIRE) y lectura de su GML.

El Catastro responde casi siempre con HTTP 200, también cuando falla, así que cada respuesta
se clasifica por su contenido: ok (parcelas), vacio («No records founded») o fallida.
"""

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Literal

import httpx
from shapely.geometry import MultiPolygon, Polygon

URL_POR_DEFECTO = "http://ovc.catastro.meh.es/INSPIRE/wfsCP.aspx"
ESPERA_POR_DEFECTO_S = 20.0
MARGEN_GRADOS = 1e-6  # unos 10 cm: el rectángulo redondeado a 7 decimales sigue conteniendo la finca

WFS = "{http://www.opengis.net/wfs/2.0}"
GML = "{http://www.opengis.net/gml/3.2}"
CP = "{http://inspire.ec.europa.eu/schemas/cp/4.0}"

SIN_PARCELAS = "No records founded"  # con la errata del propio Catastro
MOTIVO_VACIO = "El Catastro no tiene parcelas en esta zona."


@dataclass(frozen=True)
class Parcela:
    refcat: str
    superficie_catastro_m2: float  # cp:areaValue, la superficie que declara el Catastro
    geometria: Polygon | MultiPolygon  # longitud y latitud en ETRS89


@dataclass(frozen=True)
class Consulta:
    estado: Literal["ok", "vacio", "fallida"]
    motivo: str | None
    parcelas: tuple[Parcela, ...] = ()


def url_wfs() -> str:
    return os.environ.get("CATASTRO_WFS_URL") or URL_POR_DEFECTO


def espera_s() -> float:
    return float(os.environ.get("CATASTRO_TIMEOUT_S") or ESPERA_POR_DEFECTO_S)


def parcelas_en_rectangulo(
    oeste: float, sur: float, este: float, norte: float, cliente: httpx.Client | None = None
) -> Consulta:
    """Parcelas que tocan el rectángulo, en grados ETRS89. El Catastro pide la latitud primero."""
    caja = (sur - MARGEN_GRADOS, oeste - MARGEN_GRADOS, norte + MARGEN_GRADOS, este + MARGEN_GRADOS)
    return _consultar(
        {
            "service": "wfs",
            "version": "2",
            "request": "getfeature",
            "typenames": "cp:CadastralParcel",
            "srsname": "EPSG::4258",
            "bbox": ",".join(f"{valor:.7f}" for valor in caja),
        },
        cliente,
    )


def parcela_por_referencia(refcat: str, cliente: httpx.Client | None = None) -> Consulta:
    return _consultar(
        {
            "service": "wfs",
            "version": "2",
            "request": "getfeature",
            "STOREDQUERIE_ID": "GetParcel",  # así, con la errata, lo espera el Catastro
            "srsname": "EPSG::4258",
            "refcat": refcat,
        },
        cliente,
    )


def _consultar(params: dict[str, str], cliente: httpx.Client | None) -> Consulta:
    espera = espera_s()
    try:
        if cliente is None:
            with httpx.Client(timeout=espera, follow_redirects=True) as propio:
                respuesta = propio.get(url_wfs(), params=params)
        else:
            respuesta = cliente.get(url_wfs(), params=params)
    except httpx.TimeoutException:
        segundos = f"{espera:g}".replace(".", ",")
        return _fallida(f"El Catastro no ha respondido en {segundos} segundos.")
    except (httpx.HTTPError, httpx.InvalidURL):
        return _fallida("No se ha podido conectar con el Catastro.")
    if respuesta.status_code != 200:
        return _fallida(f"El Catastro ha respondido con un error (HTTP {respuesta.status_code}).")
    return leer_respuesta(respuesta.content)


def leer_respuesta(contenido: bytes) -> Consulta:
    """Clasifica la respuesta del WFS y, si trae parcelas, las lee."""
    try:
        raiz = ET.fromstring(contenido)
    except ET.ParseError:
        return _fallida("El Catastro ha devuelto una respuesta que no es XML.")
    if raiz.tag.endswith("ExceptionReport"):
        textos = [(t.text or "").strip() for t in raiz.iterfind(".//{*}ExceptionText")]
        if any(SIN_PARCELAS in texto for texto in textos):
            return Consulta("vacio", MOTIVO_VACIO)
        detalle = "; ".join(texto for texto in textos if texto) or "sin detalle"
        return _fallida(f"El Catastro ha devuelto un error: «{detalle}».")
    if raiz.tag != f"{WFS}FeatureCollection":
        return _fallida("La respuesta del Catastro no tiene el formato esperado.")
    try:
        parcelas = tuple(_leer_parcela(elemento) for elemento in raiz.iter(f"{CP}CadastralParcel"))
    except (AttributeError, TypeError, ValueError, IndexError):
        return _fallida("La respuesta del Catastro no tiene el formato esperado.")
    devueltas, encontradas = raiz.get("numberReturned", ""), raiz.get("numberMatched", "")
    if devueltas.isdigit() and encontradas.isdigit() and int(devueltas) < int(encontradas):
        return _fallida(
            f"El Catastro solo ha devuelto {devueltas} de las {encontradas} parcelas de la zona."
        )
    if not parcelas:
        return Consulta("vacio", MOTIVO_VACIO)
    return Consulta("ok", None, parcelas)


def _leer_parcela(elemento: ET.Element) -> Parcela:
    geometria = elemento.find(f"{CP}geometry")
    sistemas = {e.get("srsName") for e in geometria.iter() if e.get("srsName")}
    if any(not sistema.endswith("4258") for sistema in sistemas):
        raise ValueError(f"Coordenadas en un sistema inesperado: {sistemas}")
    # Cada PolygonPatch es una parte: un exterior y, si los hay, huecos (interior) que restan
    poligonos = [
        Polygon(
            _vertices(parte.find(f"{GML}exterior")),
            [_vertices(hueco) for hueco in parte.findall(f"{GML}interior")],
        )
        for parte in geometria.iter()
        if parte.tag in (f"{GML}PolygonPatch", f"{GML}Polygon")
    ]
    if not poligonos:
        raise ValueError("Parcela sin geometría")
    return Parcela(
        refcat=elemento.findtext(f"{CP}nationalCadastralReference").strip(),
        superficie_catastro_m2=float(elemento.findtext(f"{CP}areaValue")),
        geometria=poligonos[0] if len(poligonos) == 1 else MultiPolygon(poligonos),
    )


def _vertices(anillo: ET.Element) -> list[tuple[float, float]]:
    """gml:posList trae pares latitud longitud: se devuelven como longitud, latitud."""
    lista = anillo.find(f".//{GML}posList")
    paso = int(lista.get("srsDimension", "2"))
    numeros = [float(n) for n in lista.text.split()]
    return [(numeros[i + 1], numeros[i]) for i in range(0, len(numeros), paso)]


def _fallida(motivo: str) -> Consulta:
    return Consulta("fallida", motivo)
