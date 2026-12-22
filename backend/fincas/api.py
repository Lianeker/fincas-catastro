"""API de fincas: alta con análisis sobre el Catastro, lista y detalle.

Uso, desde backend/:  uvicorn fincas.api:app

Los endpoints son funciones normales (def): FastAPI las ejecuta en un grupo de hilos, así que
mientras una petición espera al Catastro la API sigue atendiendo a las demás.
"""

import json
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

import httpx
import shapely
from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

from fincas.analisis import analizar
from fincas.bd import Base, Finca, crear_motor, url_bd
from fincas.catastro import parcelas_en_rectangulo
from fincas.geometria import EntradaNoValida, preparar_finca

LARGO_MAXIMO_NOMBRE = 200


class FincaNueva(BaseModel):
    nombre: str
    geometria: str  # WKT
    crs: str | None = None  # obligatorio en la práctica: sin él la finca se rechaza


class ParcelaEnFinca(BaseModel):
    refcat: str
    ha_dentro: float
    pct_finca: float
    pct_parcela: float
    superficie_parcela_ha: float  # la parcela entera, según su geometría
    superficie_catastro_m2: float  # la que declara el Catastro (areaValue)
    geometria: dict  # GeoJSON de la parte común, en ETRS89


class Capa(BaseModel):
    capa: Literal["catastro"] = "catastro"
    estado: Literal["ok", "vacio", "fallida"]
    motivo: str | None


class FincaResumen(BaseModel):
    id: int
    nombre: str
    superficie_ha: float


class FincaDetalle(FincaResumen):
    parcelas: list[ParcelaEnFinca]
    capas: list[Capa]
    crs: str
    huso_utm: int
    transformacion: str
    precision_transformacion_m: float | None
    superficie_geodesica_ha: float
    sin_parcela_ha: float | None  # parte de la finca fuera de toda parcela del Catastro
    solape_ha: float | None  # parte que cae en más de una parcela
    geometria: dict  # GeoJSON de la finca, en ETRS89
    creada: datetime


def crear_app(url: str | None = None, cliente_catastro: httpx.Client | None = None) -> FastAPI:
    """Crea la API. Los tests le pasan una base en memoria y un Catastro simulado."""
    motor = crear_motor(url or url_bd())
    sesiones = sessionmaker(motor)

    @asynccontextmanager
    async def ciclo_de_vida(_app: FastAPI):
        Base.metadata.create_all(motor)  # crea la tabla si no existe
        yield
        motor.dispose()

    app = FastAPI(title="Fincas sobre el Catastro", lifespan=ciclo_de_vida)

    def sesion():
        with sesiones() as bd:
            yield bd

    @app.post("/fincas", status_code=201, response_model=FincaDetalle)
    def alta(nueva: FincaNueva, bd: Session = Depends(sesion)) -> FincaDetalle:
        nombre = nueva.nombre.strip()
        motivos = []
        if not nombre:
            motivos.append("Falta el nombre de la finca.")
        elif len(nombre) > LARGO_MAXIMO_NOMBRE:
            motivos.append(f"El nombre no puede tener más de {LARGO_MAXIMO_NOMBRE} caracteres.")
        try:
            finca = preparar_finca(nueva.geometria, nueva.crs)
        except EntradaNoValida as error:
            motivos += error.motivos
        if motivos:
            raise HTTPException(422, " ".join(motivos))
        # Si el Catastro falla, la finca se guarda igual, con la capa en estado fallida
        consulta = parcelas_en_rectangulo(*finca.geometria.bounds, cliente=cliente_catastro)
        analisis = analizar(finca, consulta)
        fila = Finca(
            nombre=nombre,
            wkt=nueva.geometria,
            crs=nueva.crs.strip(),
            geometria=_geojson(finca.geometria),
            huso=finca.huso,
            transformacion=finca.transformacion,
            precision_m=finca.precision_m,
            superficie_m2=analisis.superficie_m2,
            superficie_geodesica_m2=analisis.superficie_geodesica_m2,
            estado_catastro=analisis.estado,
            motivo_catastro=analisis.motivo,
            parcelas=[
                {
                    "refcat": parte.refcat,
                    "m2_dentro": parte.m2_dentro,
                    "pct_finca": parte.pct_finca,
                    "pct_parcela": parte.pct_parcela,
                    "superficie_parcela_m2": parte.superficie_parcela_m2,
                    "superficie_catastro_m2": parte.superficie_catastro_m2,
                    "geometria": _geojson(parte.geometria),
                }
                for parte in analisis.partes
            ],
            sin_parcela_m2=analisis.sin_parcela_m2,
            solape_m2=analisis.solape_m2,
        )
        bd.add(fila)
        bd.commit()
        bd.refresh(fila)
        return _detalle(fila)

    @app.get("/fincas", response_model=list[FincaResumen])
    def lista(bd: Session = Depends(sesion)) -> list[FincaResumen]:
        filas = bd.scalars(select(Finca).order_by(Finca.id))
        return [FincaResumen(id=f.id, nombre=f.nombre, superficie_ha=_ha(f.superficie_m2)) for f in filas]

    @app.get("/fincas/{id}", response_model=FincaDetalle)
    def detalle(id: int, bd: Session = Depends(sesion)) -> FincaDetalle:
        fila = bd.get(Finca, id)
        if fila is None:
            raise HTTPException(404, f"No existe ninguna finca con el identificador {id}.")
        return _detalle(fila)

    # Todos los errores con {"detail": "texto"}, también los que FastAPI da por defecto
    @app.exception_handler(RequestValidationError)
    async def peticion_mal_formada(_peticion, error: RequestValidationError):
        return JSONResponse({"detail": _explicar(error.errors())}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def error_http(_peticion, error: StarletteHTTPException):
        textos = {"Not Found": "No existe esa dirección.", "Method Not Allowed": "Método no permitido."}
        return JSONResponse({"detail": textos.get(error.detail, error.detail)}, status_code=error.status_code)

    @app.exception_handler(OperationalError)
    async def base_de_datos_caida(_peticion, _error: OperationalError):
        detalle = "La base de datos no está disponible. Inténtelo de nuevo en unos minutos."
        return JSONResponse({"detail": detalle}, status_code=503)

    return app


def _explicar(errores: list[dict]) -> str:
    """Los errores de validación de FastAPI, en frases."""
    frases = []
    for error in errores:
        campo = ".".join(str(parte) for parte in error["loc"][1:])
        if error["type"] == "json_invalid":
            frases.append("El cuerpo de la petición no es un JSON válido.")
        elif error["loc"][0] == "path":
            frases.append("El identificador de la finca tiene que ser un número entero.")
        elif error["type"] == "missing" and campo:
            frases.append(f"Falta el campo «{campo}».")
        elif error["type"] == "string_type" and campo:
            frases.append(f"El campo «{campo}» tiene que ser un texto.")
        else:
            frases.append("La petición tiene que ser un JSON con los campos nombre, geometria y crs.")
    return " ".join(dict.fromkeys(frases))  # sin repetir frases


def _geojson(geometria) -> dict:
    """GeoJSON con 7 decimales de grado (alrededor de 1 cm), suficiente para el mapa."""
    return json.loads(shapely.to_geojson(shapely.set_precision(geometria, 1e-7)))


def _ha(m2: float) -> float:
    return round(m2 / 10_000, 4) + 0.0  # + 0.0 convierte -0.0 en 0.0


def _detalle(f: Finca) -> FincaDetalle:
    return FincaDetalle(
        id=f.id,
        nombre=f.nombre,
        superficie_ha=_ha(f.superficie_m2),
        parcelas=[
            ParcelaEnFinca(
                refcat=p["refcat"],
                ha_dentro=_ha(p["m2_dentro"]),
                pct_finca=round(p["pct_finca"], 2),
                pct_parcela=round(p["pct_parcela"], 2),
                superficie_parcela_ha=_ha(p["superficie_parcela_m2"]),
                superficie_catastro_m2=p["superficie_catastro_m2"],
                geometria=p["geometria"],
            )
            for p in f.parcelas
        ],
        capas=[Capa(estado=f.estado_catastro, motivo=f.motivo_catastro)],
        crs=f.crs,
        huso_utm=f.huso,
        transformacion=f.transformacion,
        precision_transformacion_m=f.precision_m,
        superficie_geodesica_ha=_ha(f.superficie_geodesica_m2),
        sin_parcela_ha=None if f.sin_parcela_m2 is None else _ha(f.sin_parcela_m2),
        solape_ha=None if f.solape_m2 is None else _ha(f.solape_m2),
        geometria=f.geometria,
        creada=f.creada,
    )


app = crear_app()
