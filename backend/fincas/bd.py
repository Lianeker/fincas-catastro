"""Base de datos: una tabla de fincas, cada una con el análisis que se hizo al darla de alta."""

import os
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, String, Text, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import StaticPool

URL_POR_DEFECTO = "postgresql+psycopg://fincas:fincas@localhost:5432/fincas"  # la de compose.yaml

# JSONB en PostgreSQL y el JSON genérico en las demás bases, como la SQLite de los tests
JSON_BD = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class Finca(Base):
    __tablename__ = "fincas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200))
    wkt: Mapped[str] = mapped_column(Text)  # la geometría tal como llegó
    crs: Mapped[str] = mapped_column(Text)  # el sistema de coordenadas tal como llegó
    geometria: Mapped[dict] = mapped_column(JSON_BD)  # GeoJSON en ETRS89, longitud y latitud
    huso: Mapped[int]
    transformacion: Mapped[str] = mapped_column(Text)
    precision_m: Mapped[float | None]
    superficie_m2: Mapped[float]
    superficie_geodesica_m2: Mapped[float]
    estado_catastro: Mapped[str] = mapped_column(String(10))
    motivo_catastro: Mapped[str | None] = mapped_column(Text)
    parcelas: Mapped[list] = mapped_column(JSON_BD)  # partes comunes, sin redondear
    sin_parcela_m2: Mapped[float | None]
    solape_m2: Mapped[float | None]
    creada: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


def url_bd() -> str:
    return os.environ.get("DATABASE_URL") or URL_POR_DEFECTO


def crear_motor(url: str) -> Engine:
    if url.startswith("sqlite") and ":memory:" in url:
        # Una sola conexión compartida: si no, cada sesión vería su propia base vacía
        return create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    return create_engine(url)
