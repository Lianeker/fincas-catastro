"""Parte A: calcula las respuestas con datos del Catastro y las guarda en resultados.json.

Uso, desde backend/:  python -m fincas.parte_a [--salida RUTA]
Por defecto escribe resultados.json en la raíz del repositorio. Además muestra en pantalla las
comprobaciones que se cuentan en RESULTADOS.md.

Redondeo: hectáreas con 4 decimales (1 m²), porcentajes con 2 y metros cuadrados con 1.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import httpx
from pyproj import CRS, Proj

from fincas.analisis import analizar
from fincas.catastro import parcela_por_referencia, parcelas_en_rectangulo
from fincas.geometria import EntradaNoValida, area_geodesica_m2, area_utm_m2, huso_utm, preparar_finca

LOS_PINAREJOS = (  # EPSG:23030, ED50 / UTM huso 30
    "POLYGON ((577778.48 4455865.50, 578228.48 4455865.50, 578228.48 4456065.50, "
    "578008.48 4456065.50, 578008.48 4456265.50, 577778.48 4456265.50, 577778.48 4455865.50))"
)
FINCA_DUDOSA = "POLYGON ((578000 4456000, 578300 4456300, 578300 4456000, 578000 4456300, 578000 4456000))"
OTRAS_PARCELAS = ("27023A14100219", "38043A01700438")  # Lugo y Tenerife
SALIDA_POR_DEFECTO = Path(__file__).resolve().parents[2] / "resultados.json"


class CatastroNoDisponible(RuntimeError):
    pass


def calcular(cliente: httpx.Client | None = None) -> tuple[dict, list[str]]:
    """Devuelve el contenido de resultados.json y las comprobaciones, en texto."""
    finca = preparar_finca(LOS_PINAREJOS, "EPSG:23030")
    consulta = parcelas_en_rectangulo(*finca.geometria.bounds, cliente=cliente)
    if consulta.estado != "ok":
        raise CatastroNoDisponible(f"parcelas de Los Pinarejos: {consulta.motivo}")
    analisis = analizar(finca, consulta)
    parcelas = [
        {
            "refcat": parte.refcat,
            "ha_dentro": round(parte.m2_dentro / 10_000, 4),
            "pct_finca": round(parte.pct_finca, 2),
            "pct_parcela": round(parte.pct_parcela, 2),
        }
        for parte in analisis.partes
    ]
    centro = finca.geometria.centroid
    k2 = Proj(CRS.from_epsg(25800 + finca.huso)).get_factors(centro.x, centro.y).areal_scale
    suma_partes = sum(parte.m2_dentro for parte in analisis.partes)
    comprobaciones = [
        f"Consulta al Catastro: {datetime.now():%d-%m-%Y %H:%M}.",
        "",
        "Los Pinarejos (EPSG:23030)",
        f"- Paso a ETRS89: {finca.transformacion}, con {_es(finca.precision_m)} m de precisión declarada.",
        f"- Superficie: {_es(analisis.superficie_m2)} m² en ETRS89 / UTM huso {finca.huso} "
        f"({_es(analisis.superficie_m2 / 10_000, 4)} ha); geodésica, {_es(analisis.superficie_geodesica_m2)} m² "
        f"({_pct(analisis.superficie_geodesica_m2, analisis.superficie_m2)}).",
        f"- Geodésica por el factor de escala de la UTM para superficies en la finca (k² = {_es(k2, 6)}): "
        f"{_es(analisis.superficie_geodesica_m2 * k2)} m².",
        f"- Parcelas: {len(analisis.partes)} de las {len(consulta.parcelas)} que devuelve el rectángulo. "
        f"Las partes suman {_es(suma_partes)} m² (diferencia con la finca: "
        f"{_es(suma_partes - analisis.superficie_m2, 3)} m²) y pct_finca suma "
        f"{_es(sum(p.pct_finca for p in analisis.partes), 2)} %.",
        f"- Superficie sin parcela: {_es(analisis.sin_parcela_m2)} m²; en dos parcelas a la vez: "
        f"{_es(analisis.solape_m2)} m².",
        f"- Con los valores redondeados de resultados.json, ha_dentro suma "
        f"{_es(sum(p['ha_dentro'] for p in parcelas), 4)} ha y pct_finca "
        f"{_es(sum(p['pct_finca'] for p in parcelas), 2)} %.",
        "",
        "Otras parcelas (superficie calculada en ETRS89 / UTM de su huso)",
    ]
    otras = {}
    for refcat in OTRAS_PARCELAS:
        respuesta = parcela_por_referencia(refcat, cliente=cliente)
        parcela = next((p for p in respuesta.parcelas if p.refcat == refcat), None)
        if parcela is None:
            raise CatastroNoDisponible(f"parcela {refcat}: {respuesta.motivo or 'no aparece en la respuesta'}")
        huso = huso_utm(parcela.geometria.centroid.x)
        calculada = area_utm_m2(parcela.geometria, huso)
        declarada = parcela.superficie_catastro_m2
        otras[refcat] = {"superficie_calculada_m2": round(calculada, 1), "superficie_catastro_m2": declarada}
        geodesica, en_huso_30 = area_geodesica_m2(parcela.geometria), area_utm_m2(parcela.geometria, 30)
        comprobaciones.append(
            f"- {refcat}, huso {huso}: {_es(calculada)} m² frente a {_es(declarada, 0)} m² de areaValue "
            f"({_pct(calculada, declarada)}). Geodésica: {_es(geodesica)} m² ({_pct(geodesica, declarada)}). "
            f"En el huso 30: {_es(en_huso_30)} m² ({_pct(en_huso_30, declarada)})."
        )
    try:
        dudosa = preparar_finca(FINCA_DUDOSA, None)  # llega sin sistema de coordenadas
        finca_dudosa = {
            "aceptada": True,
            "superficie_ha": round(area_utm_m2(dudosa.geometria, dudosa.huso) / 10_000, 4),
            "motivo": "La geometría es válida y el sistema de coordenadas es conocido.",
        }
    except EntradaNoValida as error:
        finca_dudosa = {"aceptada": False, "superficie_ha": None, "motivo": str(error)}
    comprobaciones += ["", f"Finca dudosa: {'se acepta' if finca_dudosa['aceptada'] else 'no se acepta'}. "
                           f"{finca_dudosa['motivo']}"]
    datos = {
        "superficie_ha": round(analisis.superficie_m2 / 10_000, 4),
        "parcelas": parcelas,
        "otras_parcelas": otras,
        "finca_dudosa": finca_dudosa,
    }
    return datos, comprobaciones


def main(argv: list[str] | None = None, cliente: httpx.Client | None = None) -> int:
    lector = argparse.ArgumentParser(description="Calcula las respuestas de la Parte A y las guarda en JSON.")
    lector.add_argument("--salida", type=Path, default=SALIDA_POR_DEFECTO,
                        help="ruta del JSON (por defecto, resultados.json en la raíz del repositorio)")
    argumentos = lector.parse_args(argv)
    try:
        datos, comprobaciones = calcular(cliente)
    except CatastroNoDisponible as error:
        print(f"No se ha podido consultar el Catastro ({error}). No se escribe {argumentos.salida}.",
              file=sys.stderr)
        return 1
    argumentos.salida.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8", newline="\n")
    print("\n".join(comprobaciones))
    print(f"\nResultados guardados en {argumentos.salida}")
    return 0


def _es(valor: float, decimales: int = 1) -> str:
    """Número con coma decimal y punto de millares, como 135.999,5."""
    if round(valor, decimales) == 0:
        valor = 0.0  # sin «-0,0» por los errores de coma flotante
    return f"{valor:,.{decimales}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def _pct(valor: float, referencia: float) -> str:
    return f"{100 * (valor / referencia - 1):+.3f} %".replace(".", ",")


if __name__ == "__main__":
    sys.exit(main())
