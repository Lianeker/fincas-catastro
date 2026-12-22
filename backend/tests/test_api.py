import socket
from contextlib import ExitStack
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from fincas.api import crear_app

MUESTRAS = Path(__file__).parent / "fixtures"
BASE_EN_MEMORIA = "sqlite+pysqlite:///:memory:"
LOS_PINAREJOS = {
    "nombre": "Los Pinarejos",
    "geometria": "POLYGON ((577778.48 4455865.50, 578228.48 4455865.50, 578228.48 4456065.50, "
    "578008.48 4456065.50, 578008.48 4456265.50, 577778.48 4456265.50, 577778.48 4455865.50))",
    "crs": "EPSG:23030",
}
FINCA_DUDOSA = "POLYGON ((578000 4456000, 578300 4456300, 578300 4456000, 578000 4456300, 578000 4456000))"


# Respuestas del Catastro simulado: reciben la petición y devuelven la respuesta o lanzan un error
def con_muestras(peticion):
    refcat = peticion.url.params.get("refcat")
    nombre = f"getparcel-{refcat}.xml" if refcat else "bbox-los-pinarejos-margen-300m.xml"
    return httpx.Response(200, content=(MUESTRAS / nombre).read_bytes())


def sin_parcelas(peticion):
    return httpx.Response(200, content=(MUESTRAS / "bbox-mar-sin-parcelas.xml").read_bytes())


def caido(peticion):
    return httpx.Response(503, text="Service Unavailable")


def lento(peticion):
    raise httpx.ReadTimeout("simulado", request=peticion)


@pytest.fixture(autouse=True)
def sin_configuracion(monkeypatch):
    monkeypatch.delenv("CATASTRO_WFS_URL", raising=False)
    monkeypatch.delenv("CATASTRO_TIMEOUT_S", raising=False)


@pytest.fixture
def api():
    """Abre la API con una base SQLite en memoria y el Catastro simulado que se indique."""
    with ExitStack() as pila:

        def abrir(catastro=con_muestras):
            cliente = httpx.Client(transport=httpx.MockTransport(catastro))
            return pila.enter_context(TestClient(crear_app(BASE_EN_MEMORIA, cliente_catastro=cliente)))

        yield abrir


def test_alta_lista_y_detalle_con_el_contrato_del_enunciado(api):
    cliente = api()
    alta = cliente.post("/fincas", json=LOS_PINAREJOS)
    assert alta.status_code == 201
    finca = alta.json()
    assert {"id", "nombre", "superficie_ha", "parcelas", "capas"} <= finca.keys()
    assert (finca["nombre"], finca["superficie_ha"]) == ("Los Pinarejos", 13.6)
    assert finca["capas"] == [{"capa": "catastro", "estado": "ok", "motivo": None}]
    assert len(finca["parcelas"]) == 14
    mayor = finca["parcelas"][0]
    assert {k: mayor[k] for k in ("refcat", "ha_dentro", "pct_finca", "pct_parcela")} == {
        "refcat": "16255A50900041", "ha_dentro": 2.7674, "pct_finca": 20.35, "pct_parcela": 56.31
    }
    assert finca["transformacion"] == "ED50 to ETRS89 (7)"
    assert finca["geometria"]["type"] == "Polygon" and mayor["geometria"]["type"] == "Polygon"
    assert cliente.get(f"/fincas/{finca['id']}").json() == finca
    assert cliente.get("/fincas").json() == [{"id": finca["id"], "nombre": "Los Pinarejos", "superficie_ha": 13.6}]


def test_finca_dudosa_se_rechaza_con_un_texto_y_sus_dos_motivos(api):
    respuesta = api().post("/fincas", json={"nombre": "Dudosa", "geometria": FINCA_DUDOSA, "crs": None})
    assert respuesta.status_code == 422
    detalle = respuesta.json()["detail"]
    assert isinstance(detalle, str)
    assert "Falta el sistema de coordenadas" in detalle and "se cruza consigo mismo" in detalle


@pytest.mark.parametrize(
    "cuerpo, esperado",
    [
        ({"geometria": "POLYGON EMPTY", "crs": "EPSG:25830"}, "Falta el campo «nombre»."),
        ({**LOS_PINAREJOS, "nombre": "  "}, "Falta el nombre de la finca."),
        ({**LOS_PINAREJOS, "nombre": "x" * 201}, "más de 200 caracteres"),
        ({**LOS_PINAREJOS, "geometria": 42}, "El campo «geometria» tiene que ser un texto."),
        ({**LOS_PINAREJOS, "crs": "EPSG:99999"}, "No se reconoce el sistema de coordenadas"),
        ({**LOS_PINAREJOS, "geometria": "POINT (577778 4455865)"}, "ha llegado un POINT"),
        (["no", "es", "un", "objeto"], "tiene que ser un JSON con los campos"),
    ],
)
def test_entradas_no_validas_dan_422_con_un_texto(api, cuerpo, esperado):
    respuesta = api().post("/fincas", json=cuerpo)
    assert respuesta.status_code == 422
    assert esperado in respuesta.json()["detail"]


def test_cuerpo_que_no_es_json(api):
    respuesta = api().post("/fincas", content=b"{nombre: Los Pinarejos", headers={"Content-Type": "application/json"})
    assert (respuesta.status_code, respuesta.json()) == (422, {"detail": "El cuerpo de la petición no es un JSON válido."})


@pytest.mark.parametrize(
    "catastro, estado, motivo",
    [
        (sin_parcelas, "vacio", "El Catastro no tiene parcelas en esta zona."),
        (caido, "fallida", "El Catastro ha respondido con un error (HTTP 503)."),
        (lento, "fallida", "El Catastro no ha respondido en 20 segundos."),
    ],
)
def test_sin_parcelas_del_catastro_la_finca_se_guarda_igual(api, catastro, estado, motivo):
    cliente = api(catastro)
    alta = cliente.post("/fincas", json=LOS_PINAREJOS)
    assert alta.status_code == 201
    finca = alta.json()
    assert finca["capas"] == [{"capa": "catastro", "estado": estado, "motivo": motivo}]
    assert (finca["parcelas"], finca["superficie_ha"]) == ([], 13.6)
    assert cliente.get(f"/fincas/{finca['id']}").json()["capas"] == finca["capas"]


def test_catastro_wfs_url_que_no_contesta(monkeypatch):
    """Lo que hará la revisión: apuntar CATASTRO_WFS_URL a un servicio que no responde."""
    with socket.socket() as servidor:  # acepta la conexión y nunca contesta
        servidor.bind(("127.0.0.1", 0))
        servidor.listen()
        monkeypatch.setenv("CATASTRO_WFS_URL", f"http://127.0.0.1:{servidor.getsockname()[1]}/wfs")
        monkeypatch.setenv("CATASTRO_TIMEOUT_S", "0.5")
        with TestClient(crear_app(BASE_EN_MEMORIA)) as cliente:
            alta = cliente.post("/fincas", json=LOS_PINAREJOS)
    assert alta.status_code == 201
    assert alta.json()["capas"] == [
        {"capa": "catastro", "estado": "fallida", "motivo": "El Catastro no ha respondido en 0,5 segundos."}
    ]


def test_finca_que_no_existe_da_404(api):
    respuesta = api().get("/fincas/99")
    assert (respuesta.status_code, respuesta.json()) == (404, {"detail": "No existe ninguna finca con el identificador 99."})


def test_identificador_que_no_es_un_numero(api):
    respuesta = api().get("/fincas/abc")
    assert respuesta.status_code == 422
    assert respuesta.json() == {"detail": "El identificador de la finca tiene que ser un número entero."}


def test_lista_sin_fincas(api):
    assert api().get("/fincas").json() == []
