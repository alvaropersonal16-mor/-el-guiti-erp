# T21 — Carta real importada (3 de noviembre de 2026)

Fuente: https://mybakarta.com/Guiti-Hijos-CB/ohRpQQyLQG8iNHE8waFk (título «CARTA BAR EL GUITI», consultada una vez, sin reintentos). Código: `catalog.py` (IDs `c001`–`c113`, inmutables; nombre, estación y categoría). No se inventó ningún producto ni categoría; las categorías son las de la carta.

## Reparto por pantalla (rectificado por el restaurante)

Tres estaciones: **cocina general**, **montaditos** y **barra**. 113 productos. Cuando la carta ofrece tamaños o variantes, cada una es un producto con el nombre de la carta y la variante entre paréntesis (por ejemplo `Almeja Chirla (1/2 Ración)`, `Montadito de lomo (Completo con queso)`).

| Categoría de la carta | Estación | Productos |
| --- | --- | --- |
| Mariscos | Cocina | 19 |
| Rebozados y frituras | Cocina | 9 |
| Bocadillos | Montaditos | 13 |
| Montaditos y carnes (incluye Codorniz a la plancha) | Montaditos | 19 |
| Entrantes y tapas | Barra | 16 |
| Ensaladas | Barra | 2 |
| Bebidas | Barra | 23 |
| Cafés y copas | Barra | 12 |

Totales: 28 cocina, 32 montaditos, 53 barra. Los precios no se importan: la aplicación no cobra.

## No importado

- **Postres** (12 productos): el restaurante no los ha asignado a ninguna pantalla. Si van a la barra, se añaden con IDs nuevos.
- **Helados** y **Refrescos**: en la carta solo aparecen como encabezado, sin productos. Las bebidas que podrían ser refrescos (Agua, Casera) se importaron como Bebidas.

## Requieren revisión del restaurante

1. **Ensaladas a la barra**: se asignaron junto con las tapas frías. Si las hace cocina, hay que moverlas; en ese caso los montaditos esperarían por ellas.
2. **Vino blanco / Vino rosado / Vino tinto** y **Pistolero**: sin precio en la carta, con marcas o licores como descripción. Se importan como un único producto cada uno; no permiten elegir marca.
3. **Solo** (café) mantiene el nombre de la carta; en la PDA aparece bajo «Cafés y copas».
4. **Cerveza sin alcohol**: la carta la agrupa y lista Heineken 0,0 y San Miguel 0,0 tostada; se importan como `Cerveza sin alcohol (Heineken 0,0)` y `Cerveza sin alcohol (San Miguel 0,0 tostada)`.
5. **Bocadillos y Codorniz a la plancha** pasan a montaditos por indicación del restaurante. Como los montaditos esperan a cocina general, tener Bocadillos allí no los retrasa; solo esperan por Mariscos y Rebozados.
6. **Variantes como filas separadas** en cocina y en montaditos; si la pizarra física tiene una sola fila por producto, hay que decidir cómo marcar la variante.
7. **Croquetas** es un único producto («Pollo, boletus o jamón»); no permite elegir sabor.
8. Productos de la carta provisional que **no están** en la carta real: Montadito de bacon y Montadito de pechuga. `Almejas`, `Gambas al ajillo`, `Calamares a la romana`, `Navajas` y `Sepia` se sustituyen por los nombres reales.

## Pedidos históricos y migración

Los pedidos guardan el nombre y la estación originales, así que el cambio de carta no altera nada ya registrado. Las líneas antiguas pendientes de cocina cuyo producto ya no está en la carta se siguen mostrando en la pizarra de cocina bajo «Fuera de la carta actual» y se pueden recoger, deshacer y anular. Los nuevos pedidos solo aceptan nombres de la carta real. Activar/desactivar productos no está implementado.

Sí hay una migración de esquema (**v8**): añade el rol `barra` a la tabla de usuarios, que antes solo admitía cuatro roles. Se hace con copia previa automática, dentro de una transacción, conservando ids y sesiones, y se comprueban las claves foráneas antes de confirmar. Para esta migración se apagan las claves foráneas, como indica SQLite, y se verifican con `foreign_key_check`. Test: `tests/test_barra.py`. Para crear un usuario de barra: `manage_users.py --role barra`.

## Pantallas

- **Cocina general**: tabla fija con las 28 filas siempre visibles; nombre en la primera columna y casillas por llegada de izquierda a derecha (mesa pequeña, cantidad grande). Tocar una casilla recoge solo esa línea. Si la fila se llena, las casillas continúan debajo dentro de la misma fila. Con 1500 px o más se reparte en dos columnas.
- **Barra** (`?view=barra`): **por tickets, no por líneas**. Una tarjeta por comanda con la mesa grande y todas sus líneas de barra; tocarla recoge todas las líneas de ese ticket a la vez (`/api/pick-ticket`, atómico: si cambió alguna línea o versión, no se recoge nada y se avisa). Deshacer devuelve el ticket entero (`/api/undo-ticket`, mismas reglas de 120 s, autor y dispositivo). Anular sigue siendo por línea, desde la PDA. Las líneas de barra no retrasan ni activan montaditos y no cuentan para esperar a cocina. Roles: `barra` y administrador.
- **Montaditos**: sin cambios de reglas; ahora también muestra bocadillos y Codorniz como líneas de la misma tarjeta de comanda.
- **PDA**: catálogo agrupado por categoría y estación. «+» limitado a 99.

## Comprobaciones

77 tests OK (incluye catálogo, tickets de barra, deshacer, permisos, versión obsoleta, cancelación en barra, y migración v7→v8 con usuarios y sesiones). 3 de validación optimizada OK y `tests/client_t16_t20.js` PASS. Las reglas de montaditos de REGLAS.md no se han modificado; R01–R18 pasan. No se han ejecutado las pruebas de navegador `tests/browser_*.js` (Playwright) ni validado el aspecto en monitor táctil real (T22); ese archivo solo se actualizó con los nombres de la nueva carta.

## PDA móvil (cambio posterior)

Interfaz pensada para el móvil del camarero, sin botones de más/menos en la carta:

- **Carta**: selector de mesa arriba, categorías en una tira desplazable y productos en casillas grandes de dos columnas. **Un toque añade una unidad**; cada toque suma y la casilla muestra el contador.
- **Comanda** (segunda pestaña inferior, con el total): lista de lo añadido. «Quitar 1» corrige un error; **«💬 Nota»** añade un comentario de hasta 120 caracteres a la línea (por ejemplo «sin sal»), con la opción «Solo para 1 unidad» si hay varias. Productos con notas distintas son líneas distintas. Aquí están también la pausa de montaditos y el botón de enviar.
- **Mesa** (tercera pestaña): cerrar mesa, montaditos pendientes con pausa/marchar, productos pendientes con anulación e historial.
- Los comentarios se guardan en la línea (migración v9, columna `note`, 0 pérdida de datos), se ven en PDA, cocina, montaditos, barra e historial, y se respetan en el envío idempotente.
- Los borradores antiguos del móvil (formato nombre→cantidad) se convierten solos.

Pruebas: 80 tests OK (3 de notas en servidor), 3 de validación optimizada y dos scripts Node con DOM simulado (`tests/client_pda_cart.js`, `tests/client_t16_t20.js`). **No se ha probado en un móvil ni en un navegador real** ni se ha ajustado a una pantalla concreta. Los scripts `tests/browser_*.js` se reescribieron después para la PDA nueva y se ejecutan en Chromium real: ver PRUEBAS_NAVEGADOR_PDA.md.
