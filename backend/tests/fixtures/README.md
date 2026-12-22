# Respuestas guardadas del Catastro

Respuestas del WFS de parcelas catastrales (INSPIRE) de la Dirección General del Catastro, obtenidas el 22-12-2026 de `http://ovc.catastro.meh.es/INSPIRE/wfsCP.aspx` con `service=wfs`, `version=2`, `request=getfeature` y `srsname=EPSG::4258`. Sirven para probar la lectura y la clasificación de las respuestas sin depender del servicio.

| Fichero | Petición | Qué muestra |
|---|---|---|
| `getparcel-27023A14100219.xml` | `STOREDQUERIE_ID=GetParcel`, `refcat=27023A14100219` (Lugo) | Una parcela de 86 vértices; areaValue 18409 m² |
| `getparcel-38043A01700438.xml` | `STOREDQUERIE_ID=GetParcel`, `refcat=38043A01700438` (Tenerife) | Una parcela de 1209 vértices; areaValue 1944084 m² |
| `bbox-los-pinarejos-margen-300m.xml` | `typenames=cp:CadastralParcel`, `bbox=40.2447211,-2.0897949,40.2543663,-2.0784802` | 99 parcelas alrededor de Los Pinarejos, con unos 300 m de margen; 16255A50909013 tiene dos huecos |
| `bbox-mar-sin-parcelas.xml` | `typenames=cp:CadastralParcel`, `bbox=39.0000000,0.5000000,39.0010000,0.5010000` | ExceptionReport «No records founded»: estado `vacio` |
| `peticion-erronea-typename.xml` | `typenames=cp:NoExiste` | ExceptionReport con otro texto: estado `fallida` |

Todas llegaron con HTTP 200, también las dos de error.
