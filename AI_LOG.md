# Uso de IA

## Herramientas

Claude Code (modelo Claude Opus 5.5), en la terminal.

## Para qué

- Interpretación y planificar las fases.
- Explorar el WFS del Catastro y guardar las respuestas que usan los tests.
- Escribir el código, los tests y la documentación, pieza a pieza.
- Comprobar el resultado: prueba desde un clon limpio e integración continua.

## Cómo

- Instrucciones fijas en un fichero de proyecto: explicar cada pieza antes de escribirla, commits pequeños que reviso antes de hacerlos y ninguna descarga ni publicación sin mi permiso.
- Las decisiones con alternativas (transformación de ED50, superficie principal, redondeo, tiempo de espera) las elegí yo entre las opciones que proponía, con sus mediciones.
- Cada resultado se comprueba por una segunda vía (RESULTADOS.md) y en la integración continua.

## Casos en que se equivocó o se quedó corta

1. **Rejilla del IGN.** Recomendó la rejilla oficial para pasar de ED50 a ETRS89, por ser más precisa. Al comparar las transformaciones, solo «ED50 to ETRS89 (7)» dejaba los vértices de Los Pinarejos en coordenadas enteras: la finca se generó con ella y la rejilla habría desviado los resultados.
2. **Versiones para Python 3.11.** Propuso fijar las versiones del entorno local, pero numpy 2.5.5 y pyproj 3.8.0 piden Python 3.12 y la instalación habría fallado en 3.11, que admite el enunciado. Se vio al revisar los requisitos de cada paquete; la integración continua lo confirma.
3. **API de pyproj.** Para saber qué transformación se había usado, leyó atributos que no daban la respuesta (`Transformer.description` y después `.name`, que devuelve «pipeline»). Se vio al imprimir la salida.
4. **Lectura del GML.** Usó `Element.iter` con un comodín de espacio de nombres que no admite y no encontró ninguna parcela. Se vio porque la comparación de Lugo y Tenerife salió vacía.
5. **Prueba desde un clon limpio.** Dio por libres los puertos tras parar los servidores, pero en Windows el proceso de Vite seguía activo y la comprobación del proxy la respondió el servidor antiguo. Se vio al no poder borrar la carpeta del clon, y se repitió la prueba.
6. **Textos largos.** Los nombres de los tests eran frases y el README, extenso. Pedí reducirlos.
