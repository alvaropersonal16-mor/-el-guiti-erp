# Funcionamiento de referencia de TPV de hostelería

Resumen de cómo resuelven carta, comandero e impresión los sistemas conocidos, y qué
se ha reproducido en El Guiti. Se copia el **funcionamiento**, no el código ni la
marca de ningún producto.

## Patrón común

| Concepto | Odoo PoS (restaurante) | Oracle Simphony | Ágora / Lightspeed / Revo | El Guiti |
|---|---|---|---|---|
| Carta | Producto con categoría, precio e impuesto; activable | *Menu item* con definición, precio y clase | Producto, familia, precio, modificadores | ERP › Carta: nombre, categoría, estación, precio, IVA, orden, activo |
| Destino de preparación | Impresoras de preparación por categoría | *Print classes* → *order devices* (impresora o KDS) | Impresora/monitor por familia | Estación del producto (cocina, montaditos, barra) → KDS e impresora opcional |
| Modificadores | Atributos / notas | *Condiments* que siguen al artículo | Modificadores y notas de preparación | Suplementos con precio + nota libre |
| Comandero | App en tablet/móvil | Terminal móvil | PDA, tablet o móvil por WiFi | PDA web + TPV de barra |
| Pre-cuenta | *Early Receipt Printing* (Bill) | *Guest check* | Pre-cuenta / ticket de mesa | Botón «Imprimir ticket» (PDA) y «Pre-cuenta» (TPV) |
| Impresora | ePOS / IoT; ESC/POS en red | Impresoras remotas | Térmica de red | ESC/POS por TCP, puerto 9100, solo red local |
| Pases / cursos | *Course* y *Fire course* | Hold & fire | Botón *Fire* | Regla de marcha de montaditos (pausa y activación) |
| Anulaciones | Ticket de cancelación a la impresora | Void con permiso | Con motivo | Anulación con motivo y auditoría (T20) |

## Decisiones tomadas

- La carta vive en la base. Editarla no cambia las comandas ni los cargos ya hechos.
  Las líneas guardan su nombre y estación, y los cargos su precio. «Retirar» un
  producto lo desactiva y no lo borra.
- Editan la carta los encargados y la administración. Solo la administración
  configura impresoras. Todo cambio queda en auditoría con el valor anterior y el nuevo.
- Las comandas impresas solo se admiten para **cocina y barra**. Montaditos sigue
  con su pantalla, porque una impresora no puede esperar a que cocina termine ni respetar la pausa.
- La pre-cuenta dice **«Documento no válido como factura»**. Una factura simplificada
  real exige cumplir la Ley Antifraude y Verifactu, y eso no está implementado.
- Las impresoras solo aceptan IP literales de red local, nunca nombres ni IP públicas.
  La impresora «virtual» guarda el ticket como texto para hacer demos sin hardware.

## Fuentes

- Odoo, funciones de restaurante (plano de sala, impresoras de preparación, pre-cuenta, división, cursos):
  https://www.odoo.com/documentation/18.0/applications/sales/point_of_sale/restaurant.html
- Oracle Simphony, clases de artículo, *print classes* y condimentos:
  https://docs.oracle.com/en/industries/food-beverage/simphony/19.6/simcg/t_condiments_create_mi_classes_for_condiment_groups.htm
  https://docs.oracle.com/en/industries/food-beverage/simphony-essentials/sslcg/t_emc_mi_class.htm
- Lightspeed Restaurant, botón *Fire* de cursos:
  https://lightspeedhq.com.au/release-notes/restaurant/lightspeed-restaurant-7-8
- Ágora (comandero y monitores de cocina, información general):
  https://www.softwaredoit.es/agora/agora.html
- ESC/POS en red, puerto 9100 (módulo de impresoras de red para Odoo):
  https://apps.odoo.com/apps/modules/18.0/pos_escpos_network_printer
