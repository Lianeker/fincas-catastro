# Fincas sobre el Catastro

Demo de una plataforma de gestión forestal: da de alta fincas, calcula su superficie y las cruza con las parcelas del Catastro.

- `backend/fincas/`: paquete de Python.
  - `geometria.py`: lectura y validación de la finca (WKT y CRS), paso a ETRS89 y superficies.
  - `catastro.py`: consultas al WFS de parcelas del Catastro y lectura del GML.
  - `analisis.py`: recorte de las parcelas con la finca y porcentajes.
  - `parte_a.py`: comando que escribe `resultados.json`.
  - `api.py` y `bd.py`: API con FastAPI y modelo de SQLAlchemy.
- `backend/tests/`: tests, con respuestas guardadas del Catastro en `fixtures/`.
- `frontend/`: interfaz web con React, TypeScript y Leaflet.
- `resultados.json` y [RESULTADOS.md](RESULTADOS.md): respuestas de la Parte A, cómo se obtuvieron y cómo se comprobaron.
- [AI_LOG.md](AI_LOG.md): uso de la IA durante la prueba.

## Requisitos

- Python 3.11 o posterior, probado con 3.12. En 3.11, pip instala pyproj 3.7.2 en lugar de la 3.8.0, que pide 3.12; lo resuelven los marcadores de `backend/requirements.txt`.
- Node.js `^20.19.0` o `>=22.12.0` (lo pide Vite 8), con npm. Probado con Node 24.
- Docker con Docker Compose, para PostgreSQL.
- Conexión a internet para la Parte A y el alta de fincas, que consultan el Catastro, y para los fondos del mapa. Los tests no la necesitan.

## Cómo ejecutarlo

Los comandos parten de la raíz del repositorio y están escritos para bash; donde Windows cambia, se indica.

1. PostgreSQL 17 en el puerto 5432, con usuario, contraseña y base `fincas` (solo para desarrollo local). `--wait` espera a que acepte conexiones.

   ```bash
   docker compose up -d --wait
   ```

   Si el puerto 5432 está ocupado, cambie `"5432:5432"` en `compose.yaml` (por ejemplo, por `"5433:5432"`) y ajuste `DATABASE_URL` (véase [Configuración](#configuración)).

2. Entorno de Python con las dependencias. En Windows con PowerShell, el entorno se crea con `py -m venv .venv` y se activa con `.venv\Scripts\Activate.ps1`.

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r backend/requirements-dev.txt
   ```

3. Tests. No necesitan Docker ni red: el Catastro está simulado y la base de datos es SQLite en memoria.

   ```bash
   cd backend
   pytest
   ```

4. Parte A, desde `backend/`. Consulta el Catastro, escribe `resultados.json` en la raíz del repositorio y muestra las comprobaciones que recoge RESULTADOS.md. Mientras el Catastro no cambie, el fichero sale idéntico al del repositorio.

   ```bash
   python -m fincas.parte_a
   ```

5. API, desde `backend/` y con PostgreSQL en marcha. Atiende en http://127.0.0.1:8000, con la documentación interactiva en http://127.0.0.1:8000/docs, y crea la tabla al arrancar.

   ```bash
   uvicorn fincas.api:app
   ```

6. Interfaz, en otra terminal desde la raíz y con la API en marcha.

   ```bash
   cd frontend
   npm ci
   npm run dev
   ```

   Se abre en http://localhost:5173. El botón «Rellenar con el ejemplo» carga la finca Los Pinarejos.

Para parar PostgreSQL, `docker compose down`. Los datos quedan en un volumen, que `docker compose down -v` borra.

La interfaz se comprueba desde `frontend/` con `npm run build` (tipos y compilación) y `npm run lint` (Oxlint).

### Configuración

La API lee estas variables de entorno. No hay fichero `.env`, y los valores por defecto coinciden con `compose.yaml`.

| Variable | Uso | Valor por defecto |
|---|---|---|
| `DATABASE_URL` | Base de datos, como URL de SQLAlchemy | `postgresql+psycopg://fincas:fincas@localhost:5432/fincas` |
| `CATASTRO_WFS_URL` | Servicio WFS de parcelas del Catastro | `http://ovc.catastro.meh.es/INSPIRE/wfsCP.aspx` |
| `CATASTRO_TIMEOUT_S` | Segundos de espera de cada consulta al Catastro | `20` |

El servidor de desarrollo de la interfaz reenvía `/api` a `http://127.0.0.1:8000`; la variable `API_URL` cambia ese destino.

Si el Catastro falla o no responde a tiempo, la finca se guarda igualmente, con la capa `catastro` en estado `fallida` y el motivo. Por ejemplo, con una dirección en la que no escucha nada (en PowerShell, `$env:CATASTRO_WFS_URL = "http://127.0.0.1:9"` antes de arrancar la API):

```bash
CATASTRO_WFS_URL=http://127.0.0.1:9 uvicorn fincas.api:app
```

### API

| Petición | Respuesta |
|---|---|
| `POST /fincas` con `{"nombre", "geometria", "crs"}` (la geometría en WKT y el código del sistema de coordenadas) | 201 con la finca y su análisis; 422 si la entrada no es válida |
| `GET /fincas` | 200 con `[{"id", "nombre", "superficie_ha"}]` |
| `GET /fincas/{id}` | 200 con la finca; 404 si no existe |

La finca lleva los campos del contrato (`id`, `nombre`, `superficie_ha`, `parcelas` con `refcat`, `ha_dentro`, `pct_finca` y `pct_parcela`, y `capas`) y además:

- `crs`, `huso_utm`, `transformacion` y `precision_transformacion_m`: cómo se pasó la finca a ETRS89 y en qué huso se midió.
- `superficie_geodesica_ha`: la superficie sobre el elipsoide, como comprobación.
- `sin_parcela_ha` y `solape_ha`: la parte de la finca que no cae en ninguna parcela y la que cae en más de una.
- `geometria` (GeoJSON en ETRS89) y `creada`.
- En cada parcela, `superficie_parcela_ha` (la parcela entera, según su geometría), `superficie_catastro_m2` (la que declara el Catastro) y la `geometria` de la parte común.

Los errores son `{"detail": "texto"}`, en español: 422 para una entrada no válida, con todos los motivos a la vez; 404 para una finca que no existe, y 503 si la base de datos no responde.

## Parte A: respuestas con datos

- Los Pinarejos: 13,6 ha, repartidas entre 14 parcelas del Catastro. La mayor parte común, 2,7674 ha (el 20,35 % de la finca), cae en la parcela 16255A50900041.
- Parcela 27023A14100219, en Lugo: 18.412,7 m² calculados frente a los 18.409 m² que declara el Catastro.
- Parcela 38043A01700438, en Tenerife: 1.944.105,3 m² calculados frente a 1.944.084 m².
- Finca dudosa: rechazada por dos motivos, la falta de sistema de coordenadas y el límite cruzado consigo mismo.

El método, la tabla completa y cómo se comprobó cada respuesta están en [RESULTADOS.md](RESULTADOS.md).

## Decisiones

### Geometría

- **CRS obligatorio.** Sin CRS, la finca se rechaza: suponer uno podría desplazarla cientos de metros sin avisar. Vale cualquier código que entienda pyproj.
- **La finca del usuario no se repara.** Una geometría no válida se rechaza con el motivo en lenguaje llano y el punto aproximado del problema, porque cualquier arreglo cambia la superficie (la finca dudosa daría 0, 2,25 o 4,5 ha según el método). Los motivos se devuelven todos a la vez, para corregirlo todo de una vez. La validez se comprueba antes que el área: la finca dudosa, cruzada en forma de pajarita, tiene área cero y ese motivo despistaría.
- **De ED50 a ETRS89, la mejor transformación que no necesita rejillas, y nunca Ballpark.** Para Los Pinarejos es «ED50 to ETRS89 (7)», con 1,5 m de precisión; con ella, los vértices caen en coordenadas ETRS89 redondas, lo que indica que la finca se generó así. El resultado no depende de las rejillas instaladas en cada máquina, y la respuesta dice qué transformación se usó. Ballpark omite el cambio de datum y dejaría la finca a unos 170 m sin avisar; la rejilla del IGN (0,2 m) movería ligeramente los resultados respecto a esa transformación.
- **Comprobación de que la finca cae en España** antes de transformarla (longitud de -18,5 a 4,5 y latitud de 27,4 a 44,0, en grados de su propio datum): detecta un CRS equivocado o los ejes al revés.
- **Superficie en el plano ETRS89 / UTM del huso del terreno, con la geodésica como comprobación.** El huso sale de la longitud del centroide, del 28 al 31 (Tenerife, 28; Lugo, 29; Cuenca, 30). El areaValue del Catastro coincide con la superficie UTM en su huso: la UTM se aparta de él un +0,001 % en Tenerife y un +0,020 % en Lugo, y la geodésica, un +0,035 % y un +0,069 %. Además, Los Pinarejos da en UTM las 13,6 ha con que se diseñó. La finca y sus partes se miden igual, para que las sumas cuadren.

### Catastro

- **WFS INSPIRE de parcelas, consultado con el rectángulo que envuelve la finca** y un margen de 1e-6 grados (unos 10 cm), para que el redondeo a 7 decimales no deje fuera ningún borde.
- **El GML se lee completo.** Cada parcela es un MultiSurface y sus huecos se restan; leer los `posList` sueltos los sumaría.
- **Tres estados: `ok`, `vacio` y `fallida`.** El servicio responde con HTTP 200 también a los errores. «No records founded» (con la errata del propio Catastro) es `vacio`. Cualquier otra excepción, un código HTTP distinto de 200, una respuesta que no es XML, un error de conexión o un tiempo agotado es `fallida`, con el motivo en lenguaje llano. Una respuesta recortada (numberReturned menor que numberMatched) también es `fallida`: con parcelas de menos, los porcentajes saldrían mal sin avisar.
- **Si el Catastro falla, la finca se guarda igualmente**, con la capa en `fallida`.
- **Espera de 20 s por defecto.** El WFS tardó 6,5 s con un rectángulo de 1 km de lado (97 parcelas), 17,3 s con 3 km (724) y más de 60 s con 10 km; con 10 s, una finca mediana fallaría con el Catastro funcionando.
- **Una parcela del Catastro no válida se corrige** con make_valid (método structure) y se avisa en el motivo de la capa: descartarla dejaría un hueco en el análisis. La regla de no reparar se aplica a la finca del usuario.

### Análisis

- **Recorte en el plano UTM en que se mide la finca.** Recortando en grados, el borde se curva unos milímetros respecto al UTM y la suma de las partes se desviaría en torno a 1 m².
- **Se descartan las partes de menos de 1 m².** No llegan a 0,0001 ha y son bordes compartidos o el redondeo de las coordenadas del Catastro (6 decimales, unos 10 cm). En Los Pinarejos no se descarta ninguna: la menor tiene 163,6 m².
- **pct_parcela sobre la superficie de la parcela según su geometría**, medida igual que la parte: una parcela entera dentro da el 100 % (con el areaValue podría dar el 100,4 %).
- **La superficie sin parcela y la de solapes se miden y se publican.** La suma de pct_finca no se fuerza al 100 %.

### Parte A

- **Un comando que consulta el Catastro en vivo** y escribe `resultados.json`, para que los números salgan del código. Si una consulta falla, termina con error y no modifica el JSON.
- **Redondeo**: hectáreas con 4 decimales (1 m²), porcentajes con 2 y m² con 1. Las parcelas van de mayor a menor parte común.
- **Lugo y Tenerife se miden en UTM de su propio huso** (29 y 28), igual que la finca. La geodésica y el huso 30 quedan como comparación en RESULTADOS.md.

### API y base de datos

- **El análisis se guarda con la finca**, con las partes en una columna JSON (JSONB en PostgreSQL): es la foto del momento del alta y no se consulta por separado. Sin PostGIS: el cálculo se hace en Python y la base solo guarda.
- **La tabla se crea al arrancar** (`create_all`), sin migraciones.
- **Endpoints síncronos (`def`).** FastAPI los ejecuta en hilos, así que la API sigue atendiendo mientras una petición espera al Catastro. El POST espera al análisis para no cambiar su respuesta.
- **Todos los errores como `{"detail": "texto"}`**, con manejadores para la validación de FastAPI (que por defecto devuelve una lista), los 404 y 405 de Starlette (en inglés) y la base de datos caída (503).
- **Tests de la API con SQLite en memoria y el Catastro simulado** (httpx.MockTransport y respuestas guardadas en `backend/tests/fixtures/`, con su origen documentado): corren sin Docker ni red. Uno de ellos apunta `CATASTRO_WFS_URL` a un servidor que no contesta. PostgreSQL se ha probado a mano.
- **GeoJSON con 7 decimales de grado** (alrededor de 1 cm) para el mapa.

### Interfaz

- **Vite reenvía `/api` a la API**: el navegador ve un solo origen y la API no necesita CORS.
- **El formulario no trae ningún CRS elegido**, coherente con no suponer ninguno, y muestra los textos de error de la API.
- **Mapa**: OpenStreetMap o la ortofoto del PNOA de fondo, y el WMS del Catastro como capa opcional para comprobar a ojo que las partes encajan con las parcelas. La finca se dibuja encima, sin relleno.
- **`package-lock.json` en el repositorio**: `npm ci` instala las versiones probadas.

### Repositorio

- **Dependencias directas de Python fijadas**, con marcadores para pyproj (la 3.8.0 pide Python 3.12; en 3.11 se instala la 3.7.2). numpy no se fija: el código no lo importa y llega con shapely.
- **Finales de línea LF** (`.gitattributes`): se trabajó en Windows y se ejecutará en Linux o macOS. Las respuestas guardadas del Catastro se conservan tal como llegaron.

## Limitaciones

- **Fincas grandes.** El WFS tarda más cuanto mayor es el rectángulo; con la espera por defecto, una finca de más de unos 3 km de lado puede quedar con la capa en `fallida` aunque el Catastro funcione. Se puede subir `CATASTRO_TIMEOUT_S`; el rectángulo no se parte.
- **El alta espera al Catastro**, hasta `CATASTRO_TIMEOUT_S`. No hay análisis en segundo plano.
- **Precisión de la transformación**: 1,5 m en Los Pinarejos, frente a los 0,2 m de la rejilla del IGN.
- **El análisis no se actualiza**: refleja el Catastro del momento del alta.
- **Sin migraciones ni PostGIS**: un cambio en el modelo obliga a recrear la tabla, y la base no admite consultas espaciales.
- **Sin tests automáticos con PostgreSQL ni de la interfaz.** PostgreSQL se ha probado a mano.
- **Solo la capa del Catastro**: Red Natura 2000 queda fuera.
- **Sin autenticación**, y las fincas no se pueden editar ni borrar (el contrato no lo pide).
- **Solo para desarrollo**: la interfaz se sirve con el servidor de Vite, que reenvía `/api`. En producción habría que servir `frontend/dist/` y la API desde el mismo origen.

## Qué haría con más tiempo

- Análisis en segundo plano: el POST respondería al momento con la capa en un estado `pendiente` y una tarea consultaría el Catastro. Cambia la respuesta del contrato, así que lo acordaría antes.
- Partir el rectángulo de las fincas grandes en teselas consultadas en paralelo, uniendo las parcelas por referencia catastral.
- Volver a consultar el Catastro para una finca ya guardada.
- La rejilla del IGN como opción, con su precisión en la respuesta.
- Alembic para las migraciones y tests contra PostgreSQL en la integración continua.
- Tests de la interfaz (Vitest y Testing Library) y de extremo a extremo (Playwright).
- Red Natura 2000 como segunda capa: la lista `capas` ya admite más de una.
- Docker Compose con la API y la interfaz, para arrancarlo todo con un comando.

## Uso de IA

Véase [AI_LOG.md](AI_LOG.md).

## Tiempo empleado

Todo el 22-12-2026:

| Bloque | Inicio | Fin | Duración |
|---|---|---|---|
| Fase 0: arranque | 16:22 | 16:45 | 23 min |
| Fase 1.1: geometría | 16:45 | 17:41 | 56 min |
| Fase 1.2: cliente del Catastro | 17:41 | 18:07 | 26 min |
| Fase 1.3: análisis | 18:07 | 18:15 | 8 min |
| Fase 1.4: Parte A | 18:15 | 18:24 | 9 min |
| Fase 2: API y PostgreSQL (incluye recuperar Docker Desktop) | 18:25 | 18:34 | 9 min |
| Fase 3: interfaz | 18:46 | 19:56 | 1 h 10 min |
| Fase 4: cierre (README y prueba desde un clon limpio) | 19:56 | en curso | |
| **Total** | | | **3 h 21 min**, más la fase 4 |

Antes, en otra sesión, se preparó el entorno y se guardaron las muestras del Catastro; ese tiempo no se apuntó.
