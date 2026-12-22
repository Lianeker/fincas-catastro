# Fincas sobre el Catastro

[![CI](https://github.com/Lianeker/fincas-catastro/actions/workflows/ci.yml/badge.svg)](https://github.com/Lianeker/fincas-catastro/actions/workflows/ci.yml)

Demo de gestión forestal: alta de fincas, cálculo de su superficie y cruce con las parcelas del Catastro.

- `backend/fincas/`: geometría (`geometria.py`), cliente del Catastro (`catastro.py`), análisis (`analisis.py`), Parte A (`parte_a.py`) y API (`api.py`, `bd.py`).
- `backend/tests/`: tests, con respuestas del Catastro guardadas en `fixtures/`.
- `frontend/`: interfaz con React, TypeScript y Leaflet.
- `resultados.json` y [RESULTADOS.md](RESULTADOS.md): Parte A.
- [AI_LOG.md](AI_LOG.md): uso de la IA.

## Requisitos

- Python 3.11 o posterior (probado de 3.11 a 3.14).
- Node.js `^20.19.0` o `>=22.12.0` (probado con 22 y 24).
- Docker con Docker Compose.
- Acceso a internet para el Catastro y los mapas. Los tests no lo necesitan.

## Cómo ejecutarlo

Desde la raíz del repositorio:

```bash
docker compose up -d --wait                  # PostgreSQL 17 en el puerto 5432
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt

cd backend
pytest                                       # sin red ni Docker
python -m fincas.parte_a                     # escribe resultados.json en la raíz
uvicorn fincas.api:app                       # API en http://127.0.0.1:8000 (documentación en /docs)
```

En otra terminal:

```bash
cd frontend
npm ci
npm run dev                                  # http://localhost:5173
```

En Windows (PowerShell), el entorno se crea con `py -m venv .venv` y se activa con `.venv\Scripts\Activate.ps1`. Si el puerto 5432 está ocupado, cámbielo en `compose.yaml` y en `DATABASE_URL`.

### Configuración

| Variable | Valor por defecto |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://fincas:fincas@localhost:5432/fincas` |
| `CATASTRO_WFS_URL` | `http://ovc.catastro.meh.es/INSPIRE/wfsCP.aspx` |
| `CATASTRO_TIMEOUT_S` | `20` |
| `API_URL` (interfaz) | `http://127.0.0.1:8000` |

Si el Catastro falla, la finca se guarda con la capa `catastro` en `fallida` y el motivo. Para probarlo: `CATASTRO_WFS_URL=http://127.0.0.1:9 uvicorn fincas.api:app`.

### API

| Petición | Respuesta |
|---|---|
| `POST /fincas` con `{"nombre", "geometria", "crs"}` | 201 con la finca y su análisis; 422 si la entrada no es válida |
| `GET /fincas` | 200 con `[{"id", "nombre", "superficie_ha"}]` |
| `GET /fincas/{id}` | 200 con la finca; 404 si no existe |

Campos adicionales de la finca: `crs`, `huso_utm`, `transformacion`, `precision_transformacion_m`, `superficie_geodesica_ha`, `sin_parcela_ha`, `solape_ha`, `geometria` (GeoJSON) y `creada`. En cada parcela: `superficie_parcela_ha`, `superficie_catastro_m2` y `geometria`. Errores: `{"detail": "texto"}`.

## Parte A: respuestas con datos

| Pregunta | Resultado |
|---|---|
| Los Pinarejos | 13,6 ha en 14 parcelas; la mayor parte, 2,7674 ha (20,35 %), en 16255A50900041 |
| 27023A14100219 (Lugo) | 18.412,7 m² calculados; 18.409 m² declarados |
| 38043A01700438 (Tenerife) | 1.944.105,3 m² calculados; 1.944.084 m² declarados |
| Finca dudosa | Rechazada: sin CRS y con el límite cruzado |

Método y comprobaciones: [RESULTADOS.md](RESULTADOS.md).

## Decisiones

**Geometría**
- CRS obligatorio: suponerlo puede desplazar la finca cientos de metros.
- La finca no se repara: cualquier arreglo cambia la superficie (la dudosa daría 0, 2,25 o 4,5 ha según el método). Se devuelven todos los motivos de rechazo a la vez.
- ED50 a ETRS89 con la mejor transformación sin rejillas, nunca Ballpark, que omite el cambio de datum (unos 170 m de error). En Los Pinarejos, «ED50 to ETRS89 (7)» (1,5 m): deja los vértices en coordenadas ETRS89 enteras y no depende de las rejillas instaladas.
- Comprobación de que la finca cae en España: detecta un CRS equivocado o los ejes invertidos.
- Superficie en ETRS89 / UTM del huso del terreno (28 a 31), con la geodésica como control. La UTM coincide con el areaValue del Catastro (+0,001 % en Tenerife, +0,020 % en Lugo).

**Catastro**
- WFS INSPIRE por rectángulo. Estados: `ok`, `vacio` («No records founded») y `fallida` (cualquier otro error, con su motivo).
- Respuesta incompleta (numberReturned < numberMatched): `fallida`, para no calcular porcentajes con parcelas de menos.
- Espera de 20 s: el WFS tardó 6,5 s con 1 km de lado y 17,3 s con 3 km.
- Parcela del Catastro no válida: se corrige con make_valid y se avisa en el motivo.
- Los huecos de las parcelas (interiores del GML) se restan.

**Análisis**
- Recorte en el mismo plano UTM en que se mide: las partes suman la finca.
- Partes de menos de 1 m²: se descartan como astillas.
- pct_parcela sobre la geometría de la parcela. La suma de pct_finca no se fuerza al 100 %: se informan la superficie sin parcela y los solapes.

**API e interfaz**
- Análisis guardado con la finca en JSON (JSONB en PostgreSQL). Sin PostGIS: el cálculo se hace en Python.
- Endpoints síncronos: FastAPI los ejecuta en hilos y la API atiende otras peticiones mientras espera al Catastro.
- Errores siempre como `{"detail": "texto"}`; el 422 incluye todos los motivos.
- Tests con SQLite en memoria y el Catastro simulado: sin Docker ni red.
- Integración continua (GitHub Actions): tests en Python 3.11 a 3.14, con PROJ 9.5 y 9.8, y build de la interfaz. Un test compara el cálculo con `resultados.json`.
- Vite reenvía `/api` a la API: un solo origen, sin CORS.
- El formulario no preselecciona ningún CRS.

## Limitaciones

- Fincas de más de unos 3 km de lado pueden agotar la espera; se amplía con `CATASTRO_TIMEOUT_S`.
- El alta espera la respuesta del Catastro: no hay análisis en segundo plano.
- Precisión de la transformación: 1,5 m (0,2 m con la rejilla del IGN).
- El análisis no se recalcula si cambia el Catastro.
- Sin migraciones (la tabla se crea al arrancar) ni PostGIS.
- Sin tests automáticos de PostgreSQL ni de la interfaz.
- Solo la capa del Catastro; sin autenticación, edición ni borrado.
- Configuración de desarrollo: en producción, `frontend/dist/` y la API se servirían desde el mismo origen.

## Qué haría con más tiempo

- Análisis en segundo plano, con un estado `pendiente` (cambia el contrato).
- Fincas grandes: rectángulo dividido en teselas consultadas en paralelo.
- Rejilla del IGN como opción.
- Alembic y tests con PostgreSQL.
- Tests de la interfaz (Vitest, Playwright).
- Red Natura 2000 como segunda capa.
- Docker Compose con la API y la interfaz.

## Uso de IA

[AI_LOG.md](AI_LOG.md).

## Tiempo empleado

22-12-2026:

| Bloque | Inicio | Fin | Duración |
|---|---|---|---|
| Fase 0: arranque | 16:22 | 16:45 | 23 min |
| Fase 1.1: geometría | 16:45 | 17:41 | 56 min |
| Fase 1.2: cliente del Catastro | 17:41 | 18:07 | 26 min |
| Fase 1.3: análisis | 18:07 | 18:15 | 8 min |
| Fase 1.4: Parte A | 18:15 | 18:24 | 9 min |
| Fase 2: API y PostgreSQL | 18:25 | 18:34 | 9 min |
| Fase 3: interfaz | 18:46 | 19:56 | 1 h 10 min |
| Fase 4: cierre | 19:56 | 21:43 | 1 h 47 min |
| **Total** | | | **5 h 8 min** |

La preparación del entorno y de las muestras, hecha en una sesión anterior, no se cronometró.
