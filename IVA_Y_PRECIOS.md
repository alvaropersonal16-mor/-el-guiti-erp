# IVA, base imponible y verificación de precios

Estado: **PROPUESTA PENDIENTE DE VALIDAR con la gestoría.** Nada de esto es asesoramiento fiscal ni activa facturación (no hay Verifactu ni factura; la pre-cuenta no es factura).

## Qué hay y qué falta

| Dato | Estado actual |
| --- | --- |
| Productos y categorías | Los 113 de la carta real (`catalog.py`, mybakarta.com, 3-nov-2026). Postres, helados y refrescos-encabezado no están importados (ver `CARTA_T21.md`). |
| Precios | **FICTICIOS** (`price_status = simulated`). La carta del proyecto no los trae y no se han inventado precios reales. |
| IVA | **Propuesto** (`tax_status = pending`), ver abajo. |
| Suplementos | Heredan el tipo del producto al que acompañan (una sola venta). Sus precios también son de prueba. |

Hasta que un encargado importe precios verificados, `ERP › IVA y precios` muestra cuántos faltan y la demo sigue marcada como simulación.

## Reglas aplicadas (propuesta)

Fuentes consultadas: guías de gestorías y blogs del sector (no la AEAT), 9-nov-2026. **Hay que contrastarlas con la gestoría / la AEAT antes de usarlas.**

| Modalidad | Producto | Tipo propuesto | Motivo |
| --- | --- | --- | --- |
| En mesa / barra / terraza | Comida y bebida (también alcohólica) servida como servicio de hostelería | **10 %** | Servicio de hostelería y restauración (Ley 37/1992, art. 91.Uno.2.2º). |
| Para llevar | Comida preparada (cocina, montaditos, bocadillos, tapas, ensaladas) | **10 %** | Venta de comida preparada. |
| Para llevar | Bebidas alcohólicas (cerveza, vino, cava, sidra, copas, tinto de verano…) | **21 %** | Fuentes indican tipo general para alcohol vendido sin servicio. |
| Para llevar | Agua, refrescos, cerveza sin alcohol, cafés | 10 % provisional | **DUDA**: puede ser 10 % o 21 % según clasificación. |

### Clasificaciones que REQUIEREN validación expresa

- **25 productos de alcohol para llevar a 21 %** (cañas, tercios, vinos, tinto de verano, cava, sidra, Martini, Manchado, Belmonte, Carajillo, Bombón, Asiático, Cubata, Pistolero…): confirmar que se venden al 21 % cuando salen del local.
- **10 productos marcados DUDA** para llevar: Cerveza sin alcohol (Heineken 0,0 y San Miguel 0,0 tostada), Agua 1,5 l, Agua 0,33 l, Casera 0,5 l, Café americano, Cortado, Solo, Café con leche mixto y Café con leche.
- **Bebidas «con servicio» en terraza o con envase cerrado**: la propuesta trata todo lo consumido en el local como 10 %; un envase cerrado que se lleva el cliente desde la barra podría considerarse para llevar.
- **Tipos y bases ya vendidas antes de la verificación**: las líneas históricas conservan el tipo que tenían (`NULL` en las anteriores a la migración 12 → «sin clasificar»).
- Los nombres y las notas de cada producto con duda están en `tax_note` (visibles en `ERP › IVA y precios › Pendiente de validar`).

## Listado para la gestoría

`ERP › IVA y precios › Listado para la gestoría (CSV)` (`GET /api/erp/menu/tax-review.csv`, solo encargados) exporta los 113 productos con: PVP y su estado (`SIMULADO (no real)` / `VERIFICADO`), tipo en mesa y para llevar con base y cuota resultantes, estado del IVA (`PROPUESTO (sin validar)` / `VERIFICADO`), la nota o **DUDA** de cada producto y una columna `requiere_validacion`. Es de solo lectura, abre bien en Excel (UTF-8 con BOM, `;`) y no cambia nada. Mientras el estado sea *propuesto*, la carta de ERP muestra «IVA sin verificar» y «precio simulado» junto a cada producto.

## Histórico

Cada cargo guarda precio, tipo, modalidad **y si el tipo estaba verificado en ese momento** (`tax_verified`). Verificar o cambiar tipos después no reescribe lo ya vendido: el resumen de IVA separa por tipo, modalidad y estado de verificación (p. ej. «21 % para llevar, sin verificar» frente a «10 % verificado»), y los cargos anteriores a la migración 12 salen como «sin clasificar».

## Cálculo

El precio de la carta es siempre el **PVP final con IVA incluido** en céntimos.

```
base  = round(PVP × 10000 / (10000 + tipo_bp))     (mitad hacia arriba)
cuota = PVP − base                                   (base + cuota = PVP siempre)
```

Cada cargo guarda precio, tipo y modalidad (`dine_in` / `takeaway`) **en el momento de la comanda**. Cambiar la carta nunca altera cargos ya enviados. `GET /api/erp/tax/summary` desglosa PVP, base y cuota por tipo y modalidad (informativo; redondea por tipo, no por línea; no es una declaración).

## Cómo cargar los datos reales (sin tocar nada hasta verificarlos)

1. `ERP › IVA y precios › Descargar plantilla CSV` (columnas `id;nombre;pvp_eur;iva_mesa_pct;iva_llevar_pct;verificado`). Los precios simulados salen **vacíos**.
2. Rellenar con los precios reales y los tipos que valide la gestoría; poner `verificado = si` solo en las filas ya comprobadas.
3. Pegar el CSV → **Vista previa** (no cambia nada) → **Aplicar**.
   - Todo o nada: un `id` desconocido o un importe mal escrito rechazan el archivo completo.
   - Solo las filas con `verificado = si` cambian; el resto se ignora.
   - Cada cambio queda en `erp_product_history` (campo, valor anterior, nuevo, quién, cuándo, origen) y en la auditoría.
4. El panel baja el contador de pendientes. Las ediciones manuales en `ERP › Carta` también quedan en el historial pero **no** marcan nada como verificado.

Permisos: solo administración y encargados.
