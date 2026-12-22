import socket
import time
from pathlib import Path
from statistics import median

import httpx
import pytest

from fincas.catastro import leer_respuesta, parcela_por_referencia, parcelas_en_rectangulo
from fincas.geometria import area_utm_m2

MUESTRAS = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def sin_configuracion(monkeypatch):
    """Los tests no dependen de las variables de entorno de quien los ejecuta."""
    monkeypatch.delenv("CATASTRO_WFS_URL", raising=False)
    monkeypatch.delenv("CATASTRO_TIMEOUT_S", raising=False)


def muestra(nombre):
    return (MUESTRAS / nombre).read_bytes()


def catastro_simulado(estado=200, contenido=b"", error=None, peticiones=None):
    """Cliente httpx que no sale a la red: responde lo indicado o lanza el error."""

    def responder(peticion):
        if peticiones is not None:
            peticiones.append(peticion)
        if error is not None:
            raise error("simulado", request=peticion)
        return httpx.Response(estado, content=contenido)

    return httpx.Client(transport=httpx.MockTransport(responder))


def vertices(geometria):
    partes = getattr(geometria, "geoms", [geometria])
    return sum(len(p.exterior.coords) + sum(len(h.coords) for h in p.interiors) for p in partes)


def test_getparcel_de_lugo_con_los_ejes_en_orden_longitud_latitud():
    consulta = leer_respuesta(muestra("getparcel-27023A14100219.xml"))
    assert (consulta.estado, consulta.motivo) == ("ok", None)
    [parcela] = consulta.parcelas
    assert (parcela.refcat, parcela.superficie_catastro_m2) == ("27023A14100219", 18409)
    # El GML empieza por «42.930699 -7.620378», latitud y longitud
    assert parcela.geometria.exterior.coords[0] == (-7.620378, 42.930699)
    assert vertices(parcela.geometria) == 86
    assert parcela.geometria.is_valid


def test_getparcel_de_tenerife():
    [parcela] = leer_respuesta(muestra("getparcel-38043A01700438.xml")).parcelas
    assert (parcela.refcat, parcela.superficie_catastro_m2) == ("38043A01700438", 1944084)
    assert vertices(parcela.geometria) == 1209
    assert parcela.geometria.is_valid


def test_rectangulo_de_los_pinarejos_con_huecos_que_restan():
    consulta = leer_respuesta(muestra("bbox-los-pinarejos-margen-300m.xml"))
    assert consulta.estado == "ok" and len(consulta.parcelas) == 99
    assert all(p.refcat.startswith("16255A") and p.geometria.is_valid for p in consulta.parcelas)
    huecos = {p.refcat: len(p.geometria.interiors) for p in consulta.parcelas if p.geometria.interiors}
    assert huecos == {"16255A50909013": 2}
    # Si los huecos se sumaran o los ejes fueran al revés, las superficies no cuadrarían con areaValue
    diferencias = [area_utm_m2(p.geometria, 30) / p.superficie_catastro_m2 - 1 for p in consulta.parcelas]
    assert abs(median(diferencias)) < 0.0005
    assert max(map(abs, diferencias)) < 0.01


def test_sin_parcelas_en_la_zona_es_vacio():
    consulta = leer_respuesta(muestra("bbox-mar-sin-parcelas.xml"))
    assert (consulta.estado, consulta.motivo) == ("vacio", "El Catastro no tiene parcelas en esta zona.")


def test_otra_excepcion_del_catastro_es_fallida_con_su_texto():
    consulta = leer_respuesta(muestra("peticion-erronea-typename.xml"))
    assert consulta.estado == "fallida"
    assert "Unknown CP:NOEXISTE parameter" in consulta.motivo


def test_coleccion_sin_parcelas_es_vacio():
    xml = b'<FeatureCollection xmlns="http://www.opengis.net/wfs/2.0" numberMatched="0" numberReturned="0"/>'
    assert leer_respuesta(xml).estado == "vacio"


def test_respuesta_recortada_es_fallida():
    xml = muestra("getparcel-27023A14100219.xml").replace(b'numberMatched="1"', b'numberMatched="5"')
    consulta = leer_respuesta(xml)
    assert consulta.estado == "fallida"
    assert "1 de las 5 parcelas" in consulta.motivo


@pytest.mark.parametrize(
    "simulado, esperado",
    [
        (dict(estado=500, contenido=b"Internal Server Error"), "HTTP 500"),
        (dict(contenido=b"<html><body>En mantenimiento</html>"), "no es XML"),
        (dict(contenido=b""), "no es XML"),
        (dict(contenido=b"<html><body>En mantenimiento</body></html>"), "formato esperado"),
        (dict(error=httpx.ReadTimeout), "no ha respondido en 20 segundos"),
        (dict(error=httpx.ConnectError), "No se ha podido conectar"),
    ],
)
def test_fallos_del_servicio_dan_capa_fallida_con_motivo(simulado, esperado):
    consulta = parcela_por_referencia("27023A14100219", cliente=catastro_simulado(**simulado))
    assert consulta.estado == "fallida"
    assert esperado in consulta.motivo


def test_peticion_por_rectangulo_a_la_url_configurada_y_con_la_latitud_primero(monkeypatch):
    monkeypatch.setenv("CATASTRO_WFS_URL", "http://catastro.simulado/wfs")
    peticiones = []
    cliente = catastro_simulado(contenido=muestra("bbox-mar-sin-parcelas.xml"), peticiones=peticiones)
    parcelas_en_rectangulo(-2.09, 40.24, -2.07, 40.26, cliente=cliente)
    [peticion] = peticiones
    assert (peticion.url.host, peticion.url.path) == ("catastro.simulado", "/wfs")
    assert peticion.url.params["typenames"] == "cp:CadastralParcel"
    assert peticion.url.params["srsname"] == "EPSG::4258"
    # Latitud mínima, longitud mínima, latitud máxima, longitud máxima, con 1e-6 grados de margen
    assert peticion.url.params["bbox"] == "40.2399990,-2.0900010,40.2600010,-2.0699990"


def test_peticion_por_referencia_a_la_url_del_catastro_por_defecto():
    peticiones = []
    cliente = catastro_simulado(contenido=muestra("getparcel-27023A14100219.xml"), peticiones=peticiones)
    parcela_por_referencia("27023A14100219", cliente=cliente)
    [peticion] = peticiones
    assert str(peticion.url).startswith("http://ovc.catastro.meh.es/INSPIRE/wfsCP.aspx?")
    assert peticion.url.params["STOREDQUERIE_ID"] == "GetParcel"
    assert peticion.url.params["refcat"] == "27023A14100219"


def test_un_catastro_que_no_contesta_agota_la_espera_configurada(monkeypatch):
    with socket.socket() as servidor:  # acepta la conexión y nunca contesta
        servidor.bind(("127.0.0.1", 0))
        servidor.listen()
        monkeypatch.setenv("CATASTRO_WFS_URL", f"http://127.0.0.1:{servidor.getsockname()[1]}/wfs")
        monkeypatch.setenv("CATASTRO_TIMEOUT_S", "0.5")
        inicio = time.perf_counter()
        consulta = parcela_por_referencia("27023A14100219")
        duracion = time.perf_counter() - inicio
    assert (consulta.estado, consulta.motivo) == ("fallida", "El Catastro no ha respondido en 0,5 segundos.")
    assert duracion < 5
