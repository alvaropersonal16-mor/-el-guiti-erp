# Pruebas de navegador de la PDA de tarjetas táctiles — 3 de noviembre de 2026

## Cómo ejecutarlas

`node tests/run_browser.js [filtro]` (opcional `SHOT_DIR=<carpeta>` para capturas). El ejecutor usa el Playwright ya presente en la caché de npx y el Chromium ya instalado por Playwright (sin descargas); si no hubiera Chromium usaría Edge. Cada prueba arranca su **propia demo vacía y temporal** (`run_demo.py --demo-local`, puerto libre, base temporal) y la cierra al terminar; nunca usa `guiti.db`. Los ayudantes comunes (`PDA.tap`, `PDA.badge`, `PDA.send`, `PDA.post`…) los define el ejecutor.

## Resultado (Chromium 140, Windows, emulación táctil)

10 de 10 pruebas de navegador PASS en dos ejecuciones completas consecutivas, sin fallos. Regresión: 80 tests Python OK, 3 de validación optimizada OK, dos scripts de lógica cliente en Node OK.

| Prueba | Qué verifica (en navegador real) |
| --- | --- |
| `browser_pda_cards.js` (nueva) | Selección de mesa; varios toques sobre una tarjeta y contador de tarjeta y de pestaña Comanda; las 8 categorías muestran solo sus productos y conservan contadores; no hay botones +/−; «Quitar 1» reduce y elimina líneas; notas (límite 120, a una unidad, a toda la línea, cancelar); un toque nuevo no se mezcla con una línea con nota; límite de 99; borradores independientes por mesa y tras recargar; envío con notas y estaciones correctas; sincronización sin recargar con cocina, montaditos y barra; recogida en cocina (casilla), en barra (ticket entero) y activación del montadito |
| `browser_pda_responsive.js` (nueva) | 320×568, 360×640, 390×844, 412×915, 844×390 (apaisado) y 768×1024: sin desbordamiento horizontal en Carta/Comanda/Mesa, tarjetas ≥56 px de alto y ≥100 de ancho, 2 o más columnas desde 360 px, objetivos táctiles ≥44 px, barra inferior anclada, último producto y botón Enviar accesibles por encima de la barra, diálogo de nota dentro de la pantalla |
| `browser_smoke.js`, `t06`, `t07`, `t08`, `t10`, `t12`, `t14`, `recovery` | Reescritas sin +/−: flujo de tres vistas, doble toque, respuesta perdida, borradores por mesa, actualización sin perder foco, casillas táctiles de montaditos, respuestas antiguas y desconexión, visitas, migración de borradores antiguos y rechazo corregible |

## Cambios de código surgidos de las pruebas

- **Bug real corregido** en `index.html`: en pantallas de hasta 650 px la regla `main{padding:10px}` anulaba el margen inferior y la barra de pestañas tapaba el último producto y el botón «Enviar comanda». Ahora `main#view` conserva ese margen (más el área segura del móvil). No se ha rediseñado nada más.
- Las pruebas de navegador antiguas hacían POST directos sin CSRF ni versión (anteriores a T17/T19); ahora usan `PDA.post`, que pasa por `authFetch` de la propia página.
- La prueba de rechazo definitivo ya no puede enviar 100 unidades (la PDA limita a 99); ahora usa un producto retirado de la carta en un borrador antiguo y comprueba que se corrige con «Quitar 1».

## Qué se ha verificado realmente y qué no

Verificado en un navegador automatizado real: todo lo de la tabla anterior, con las capturas de referencia de `tests/capturas/` (360×640 carta/bebidas/comanda/nota/mesa, 320×568 comanda y 844×390 carta), revisadas visualmente.

No verificado:
- **Dispositivo físico** (PDA/móvil real, Wi-Fi del bar, teclado y zoom del sistema, pantalla táctil real). El toque es emulado por Chromium.
- **Safari/iOS y Firefox**; solo se probó Chromium.
- **Login real**: las pruebas usan la demo sin login. La cabecera de un camarero (solo botón PDA) no se ha medido.
- **Pantallas de cocina, montaditos y barra en monitores táctiles grandes**: se usan en las pruebas de flujo, no se ha comprobado su diseño en esos tamaños (T22).

## Optimización de cabecera (3 de noviembre, mismo día)

Cambios solo visuales en `index.html`: en pantallas de hasta 900 px de ancho o 500 px de alto la cabecera pasa a una fila de 44 px (iconos sin texto, estado de conexión recortable y en rojo cuando no se puede escribir); la mesa y las categorías comparten una barra fija bajo la cabecera, visible en todas las pestañas con categorías ocultas fuera de Carta; en apaisado la cabecera se desplaza y la barra queda arriba. Sin cambios de lógica.

Medido en Chromium (`browser_pda_responsive.js`, ampliada): cabecera 44 px en los seis tamaños (antes 97–195 px); zona fija superior ≈102 px y pantalla útil entre 50 y 84 % según el tamaño (320×568: 71 %); mesa y categorías visibles tras desplazar; cabecera de camarero (rol emulado, solo botón PDA) ≤48 px; tarjetas ≥60 px, categorías y selector ≥44 px, navegación ≥56 px (≥48 px en horizontal). Capturas actualizadas en `tests/capturas/`.

Resultado: 10 de 10 pruebas de navegador PASS en dos ejecuciones completas, 80 tests Python OK, 3 de validación optimizada OK y los dos scripts Node OK.

Limitaciones añadidas: en 320×568 la carta sigue en una columna; la categoría activa puede quedar parcialmente fuera de la tira al desplazarla (no se centra sola); el estado de conexión se recorta con puntos suspensivos en pantallas estrechas (texto completo en `title` y fondo rojo si no se puede escribir, comprobado solo por código y capturas); sigue sin probarse en móvil físico, otros navegadores ni login real.

## Observaciones de diseño (anteriores a la optimización, resueltas la primera)

- ~~La cabecera de la demo/administrador ocupa 144–195 px y es fija~~ — resuelta (44 px).
- En apaisado (844×390) cabe una sola fila de tarjetas entre la cabecera y la barra inferior.
- En 320 px de ancho la carta tiene una sola columna y «Quitar 1» se parte en dos líneas.
