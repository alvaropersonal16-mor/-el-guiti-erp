# Impresión de comandas en barra (2 impresoras Ethernet ESC/POS de 80 mm)

**No se ha conectado ninguna impresora real.** Hay dos impresoras *virtuales inactivas* ya preparadas (`Barra 1 · Bebidas`, `Barra 2 · Tapas`) que guardan el ticket como texto en `impresiones/` junto a la base. Las tablets/KDS de barra (`/kds/bebidas`, `/kds/tapas`, `/?view=barra`) **siguen funcionando** como respaldo.

## Configuración (ERP › Impresoras, solo administración)

| Impresora | Estaciones | Destinos | Líneas que recibe |
| --- | --- | --- | --- |
| 1 · Bebidas | barra | bebidas | bebidas, cafés y copas |
| 2 · Tapas | barra | tapas | tapas frías, ensaladas, pulpo y lo asignado a barra-tapas |

Para pasar a real: cambiar el tipo a *red*, poner la IP local fija (solo IP privada, puerto 9100) y activarla. Cocina puede añadirse con `cocina`; montaditos no imprime (conserva su pantalla).

## Contenido del ticket (80 mm, 48 columnas)

```
 MESA G7                (triple tamaño)      /   PEDIDO PARA / LLEVAR (triple tamaño)
 Salón grande                                    ANA GARCÍA
 Comanda #12  BARRA - BEBIDAS   Enviada 21:05    RECOGIDA 21:30  09/11
 ================================               Pedido LL-0007
 2 x Caña estrella levante                       !! URGENTE: ACTIVADO TARDE !!   (si procede)
    >> sin hielo
```

Muestra número de mesa (o «PEDIDO PARA LLEVAR»), zona o nombre del cliente, número de comanda, hora de envío, hora de recogida, productos, cantidades, suplementos y notas.

## Cola persistente y estados

| Estado | Significado | Qué hace el sistema |
| --- | --- | --- |
| `pending` | en cola | se envía en el siguiente ciclo |
| `sending` | reclamado, enviando | un único proceso lo reclama |
| `printed` | la impresora aceptó el ticket | — |
| `error` | **no se pudo conectar** (nada salió) | reintento automático seguro: 5 s, 15 s, 45 s, 2 min, 5 min |
| `failed` | agotados 5 intentos | requiere persona |
| `uncertain` | conexión abierta y envío cortado, o el servidor cayó enviando | **nunca se reenvía solo** |
| `cancelled` | sustituido por una reimpresión | — |

- **Sin duplicados**: cada ticket tiene clave única (comanda + impresora + estación). Reenviar la misma comanda no crea otro trabajo.
- **Estado incierto**: una persona mira el papel y elige *«Ya salió»* (lo marca impreso sin reenviar) o *Reimprimir* (confirma el posible duplicado, con motivo).
- **Reimpresión controlada**: motivo obligatorio, auditoría (`print_reprint`) y, si el original constaba como impreso, permiso de encargado. El original se conserva.
- Tras un reinicio, un `sending` más antiguo de 60 s pasa a `uncertain`; los `error` se reintentan.
- El panel «Mensajes y cola» muestra cuántos trabajos requieren atención.

## Pruebas

`tests/test_printq.py` (13): reparto por destino, ticket de mesa y de pedido para llevar, impresión al activar, sin doble ticket por reintento de comanda, error y reintento, límite de intentos, incierto sin reenvío, resolución, reimpresión, caída del servidor enviando, respaldo KDS y permisos. Los fallos se simulan en impresoras virtuales (`refuse`, `drop_after_send`).

## Pendiente antes de usar impresoras reales

- Probar con las impresoras físicas: página de códigos (CP858), ancho, corte y buzzer.
- Reservar IP fijas y comprobar que la impresora cierra el socket tras recibir el ticket. Algunas no devuelven acuse; por eso un corte tras conectar se trata siempre como incierto.
