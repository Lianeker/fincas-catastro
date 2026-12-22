# Resultados de la Parte A

Las respuestas están en [`resultados.json`](resultados.json), con el formato del enunciado. Las genera este comando, que consulta el servicio WFS del Catastro:

```
cd backend
python -m fincas.parte_a
```

El comando pide al Catastro las parcelas del rectángulo que contiene Los Pinarejos y, por referencia, las parcelas de Lugo y de Tenerife. Escribe `resultados.json` en la raíz del repositorio y muestra en pantalla las comprobaciones que se recogen aquí. Si el Catastro no responde, termina con un error y no modifica el fichero.

Los valores de este documento son los de la ejecución del 22-12-2026 a las 18:16. Los tests (`backend/tests/test_parte_a.py`) ejecutan el mismo comando con las respuestas del Catastro guardadas ese día y obtienen los mismos valores.

Redondeo: hectáreas con 4 decimales (1 m²), porcentajes con 2 y metros cuadrados con 1.

## Cómo se calcula

1. **Sistema de coordenadas.** La finca viene en ED50 / UTM huso 30 (EPSG:23030) y el Catastro trabaja en ETRS89 (EPSG:4258). Para pasar de uno a otro se usa la transformación más precisa para la zona entre las que no necesitan ficheros de rejilla: «ED50 to ETRS89 (7)», con 1,5 m de precisión declarada. Las que usan rejillas se descartan aunque estén instaladas, para que el resultado sea el mismo en cualquier equipo. Nunca se acepta una transformación aproximada («Ballpark»), que no cambia de datum.
2. **Superficie.** En metros, en el plano ETRS89 / UTM del huso del terreno: el 30 para Los Pinarejos. Es el método con el que coincide la superficie que declara el Catastro (apartado 3). La superficie geodésica, sobre el elipsoide GRS80, se calcula como comprobación.
3. **Parcelas.** El Catastro devuelve las 19 parcelas que tocan el rectángulo que contiene la finca. Cada una se recorta con el polígono exacto de la finca, en el mismo plano UTM en que se mide la finca. Se descartan las que no la tocan o solo comparten borde: las de parte común menor de 1 m². En Los Pinarejos este umbral no descarta ninguna; la menor parte común mide 163,6 m².
4. **Porcentajes.** `pct_finca` es la parte común entre la superficie de la finca. `pct_parcela` es la parte común entre la superficie de la parcela entera, medida igual que la parte, a partir de su geometría.

## 1. Superficie de la finca

**13,6000 ha** (135.999,5 m² en ETRS89 / UTM huso 30).

Cómo se comprobó:

- La finca es una L de dos rectángulos: 450 × 200 m + 230 × 200 m = 136.000 m² en el plano ED50 / UTM 30 de sus coordenadas. Con la transformación elegida, sus vértices caen en ETRS89 / UTM 30 en metros enteros, al centímetro (577669, 4455657; 578119, 4455657; 578119, 4455857…). Eso indica que la finca se trazó en ETRS89 y se pasó a ED50 con esa misma transformación. Los 0,5 m² que faltan hasta 136.000 vienen de esos milímetros.
- Sin cambiar de datum, la finca quedaría desplazada 235,5 m y se cruzaría con otras parcelas.
- La superficie geodésica es 136.088,0 m², un 0,065 % más. La diferencia es el factor de escala de la UTM: a 0,9° del meridiano central del huso, la proyección reduce las superficies ese 0,065 % (k² = 0,999349). La superficie geodésica multiplicada por k² da 135.999,5 m², la superficie UTM.

## 2. Parcelas que ocupa la finca

14 parcelas, de mayor a menor parte común:

| Referencia catastral | ha dentro | % de la finca | % de la parcela |
|---|---:|---:|---:|
| 16255A50900041 | 2,7674 | 20,35 | 56,31 |
| 16255A50900027 | 1,9430 | 14,29 | 39,66 |
| 16255A50909011 | 1,6939 | 12,46 | 17,36 |
| 16255A50900048 | 1,4594 | 10,73 | 99,67 |
| 16255A50900049 | 1,3256 | 9,75 | 92,10 |
| 16255A50900043 | 1,3144 | 9,67 | 100,00 |
| 16255A50900026 | 1,0908 | 8,02 | 52,06 |
| 16255A50900042 | 0,6885 | 5,06 | 100,00 |
| 16255A50900050 | 0,5918 | 4,35 | 36,17 |
| 16255A50900025 | 0,3671 | 2,70 | 13,51 |
| 16255A50909015 | 0,3021 | 2,22 | 11,33 |
| 16255A50900051 | 0,0208 | 0,15 | 1,02 |
| 16255A51000079 | 0,0187 | 0,14 | 1,81 |
| 16255A51000080 | 0,0164 | 0,12 | 0,79 |

**¿Cuadra la suma con la pregunta 1?** Sí. Sin redondear, las 14 partes suman 135.999,5 m², lo mismo que la finca (la diferencia queda por debajo de 0,001 m²), y `pct_finca` suma 100,00 %. El Catastro cubre la finca entera y sin solapes: ningún punto de la finca queda fuera de toda parcela ni cae en dos a la vez. Con los valores redondeados de `resultados.json`, `ha_dentro` suma 13,5999 ha y `pct_finca`, 100,01 %: son catorce redondeos de hasta 0,5 m² y 0,005 puntos cada uno.

Además:

- 16255A50900042 y 16255A50900043 quedan enteras dentro de la finca, y 16255A50900048 casi entera (99,67 %).
- 16255A50909011 y 16255A50909015 son las parcelas 9011 y 9015 del polígono 509. En rústica, las numeradas a partir de 9000 suelen ser caminos, arroyos u otro dominio público.
- Las tres últimas son franjas de entre 160 y 210 m² en el borde de la finca.

## 3. Otras parcelas

| Parcela | Huso | Calculada (UTM de su huso) | Catastro (areaValue) | Diferencia | Geodésica | En el huso 30 |
|---|---:|---:|---:|---:|---:|---:|
| 27023A14100219 (Lugo) | 29 | 18.412,7 m² | 18.409 m² | +0,020 % | +0,069 % | +0,339 % |
| 38043A01700438 (Tenerife) | 28 | 1.944.105,3 m² | 1.944.084 m² | +0,001 % | +0,035 % | +4,304 % |

Las dos últimas columnas son la diferencia con areaValue de la superficie geodésica y de la calculada en el huso 30.

**La diferencia.** Calculada en el plano UTM del huso de cada parcela (el 29 para Lugo y el 28 para Tenerife), la superficie coincide con la del Catastro a menos de un 0,02 %: 3,7 m² en Lugo y 21,3 m² de 194 ha en Tenerife. Ese resto se explica por el redondeo. El GML da las coordenadas con 6 decimales de grado, unos 10 cm, y areaValue es un número entero de m², así que pesa más en parcelas pequeñas como la de Lugo. Las 99 parcelas del rectángulo de Los Pinarejos guardado para los tests confirman el patrón: diferencia mediana del 0,000 %, entre −0,61 % y +0,41 %, y las mayores en parcelas de menos de 1.300 m².

La superficie geodésica queda por encima (18.421,7 m², +0,069 %, y 1.944.766,1 m², +0,035 %) porque la UTM reduce las superficies según la distancia al meridiano central del huso. Los datos indican que el Catastro mide areaValue en el plano UTM. Calcular las dos parcelas en el huso 30, como Los Pinarejos, daría 18.471,4 m² (+0,34 %) y 2.027.764,7 m² (+4,3 %): cada huso solo es preciso dentro de su franja, y la parcela de Tenerife queda a 13,4° del meridiano central del huso 30.

## 4. Finca dudosa

**No se acepta** (`aceptada: false`, `superficie_ha: null`), por dos motivos que el programa da a la vez:

- **No indica el sistema de coordenadas.** Por sus números parece ED50 / UTM 30 y cae encima de Los Pinarejos, pero suponerlo sería inventar el dato del que depende todo lo demás.
- **Su límite se cruza consigo mismo** en el punto (578150, 4456150): tiene forma de pajarita. No se repara automáticamente porque cualquier reparación cambia la superficie sin avisar. Con la fórmula del polígono mide 0 ha; `make_valid` la convierte en dos triángulos que suman 4,5 ha, y `buffer(0)` deja uno solo, de 2,25 ha.

El motivo de `resultados.json` es el mismo texto que devuelve la API, pensado para quien envía la finca.

## Cómo reproducirlo y comprobarlo

- `python -m fincas.parte_a`, desde `backend/`, regenera `resultados.json` y muestra estas comprobaciones.
- `pytest`, desde `backend/`, ejecuta el mismo cálculo con las respuestas del Catastro guardadas el 22-12-2026. Comprueba, entre otras cosas, que las partes suman la finca, que la superficie geodésica por k² da la UTM, que los huecos de las parcelas restan y que la finca dudosa se rechaza por sus dos motivos.
- Los datos del Catastro pueden cambiar. Si cambian las parcelas de la zona, el comando dará otros valores, y los tests, que usan las respuestas guardadas, seguirán dando estos.
