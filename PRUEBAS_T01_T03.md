# Resultados T01, T02 y T03

Fecha: 2 de noviembre de 2026. Trabajo en orden, autorizado sin confirmaciones intermedias. Solo estos tres tickets después de T00. No se ha hecho commit ni push.

## T01 — reglas y ejemplos

Creado `REGLAS.md` con estados y ejemplos R01–R11: recogida por línea con cantidad completa, pausa independiente de activación, adelanto, cocina previa y comandas posteriores de la misma mesa, independencia entre mesas, deshacer y visitas de mesa. Se documentan expresamente las decisiones de desarrollo adoptadas de la propuesta del plan; no se afirma una validación presencial ni una confirmación individual del restaurante.

No se modificó el comportamiento de la aplicación. Comprobación tras documentar reglas:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Resultado: **3 tests correctos**, sin regresión respecto de T00. T01 cerrado como contrato de desarrollo bajo la autorización de trabajo autónomo.

## T02 — pruebas de reglas actuales y objetivo

Se añadieron `tests/http_fixture.py` y `tests/test_rules.py`. Cada caso tiene su propio servidor HTTP en puerto libre y SQLite temporal; se restauran las variables globales y se elimina la carpeta al terminar. No se utiliza `/api/reset` ni la base real.

Se ejecutó:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Resultado antes de T03: **17 tests: 14 correctos, 2 fallos esperados y 1 omitido**. El registro local generado es `tests/resultado_t02.log` (ignorado por Git). Se volvieron a ejecutar únicamente los dos objetivos para inspeccionar sus trazas, recogidas en `tests/objetivos_t02.log`:

- R01 / T09: después de recoger Lomo, Bacon tiene `picked` en lugar de seguir pendiente. Fallo esperado específico de la retirada de todo el lote.
- R10 / T09–T19: la segunda recogida de Bacon devuelve 400 porque ya se retiró junto con Lomo; impide completar la prueba del deshacer independiente. No se afirma que el deshacer por línea esté implementado ni verificado.
- R11 / T14: omitido explícitamente porque no hay sesiones, cierre ni contrato HTTP. No se inventa un endpoint ni se implementa T14.

Se cubren mixta, solo montaditos sin pausa y con pausa, cocina previa de la misma mesa, dos comandas con lotes distintos, mesas independientes, reanudar antes y después de activarse, adelantar, pausa sobre activación alcanzada y persistencia de la activación tras nuevas comandas y deshacer. También se caracteriza la recogida y deshacer conjuntos actuales para distinguirlos del objetivo futuro.

Los fallos esperados y el omitido son pendientes conocidos, no pruebas superadas de esas funcionalidades. Al abordar T09/T19 deberán retirarse los marcadores y actualizarse la caracterización; unittest considerará un éxito inesperado como resultado no correcto de la batería. No se cambiaron las reglas funcionales para que pasasen. T02 cerrado.

## T03 — limitar archivos públicos

Antes del cambio se añadieron pruebas con una raíz ficticia que contiene realmente HTML, una base ficticia, copias, archivos de código, `.env`, un directorio de backups y un archivo fuera de la raíz. Comando:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_public_files.py -v
```

Resultado anterior al arreglo: **30 subcasos fallaron** por servir archivos o directorios que debían devolver 404 (`tests/antes_t03.log`). Esto reproduce el defecto conocido del ticket con archivos temporales, sin consultar archivos privados del restaurante.

Cambio acotado en `server.py`: `Handler.send_head()` autoriza únicamente `/` e `/index.html`, con query opcional para seleccionar vista. Abre el archivo fijo `index.html` y rechaza que ese nombre resuelva mediante enlace a otro archivo. No publica directorios, no utiliza la ruta solicitada para localizar archivos y GET/HEAD comparten la restricción. API GET de estado y endpoints POST mantienen su contrato y comportamiento. No se mueve ni rediseña el HTML. Si en otro ticket se extraen CSS/JS a archivos, habrá que publicarlos explícitamente.

`tests/test_public_files.py` comprueba:

- 6 URLs autorizadas por GET y HEAD: HTML íntegro, Content-Type HTML, longitud y cuerpo vacío en HEAD.
- 25 rutas denegadas por ambos métodos (50 subcasos): base y auxiliares SQLite, código, copias, `.env`, carpetas, rutas con `..`, separadores codificados, codificación doble, nombre codificado, sufijo tipo ADS de Windows y query sobre archivo privado. Responden 404 y no incluyen el contenido privado.
- API de envío, estado, recogida y activación automática con la restricción activa.

Comprobación final de todas las pruebas:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Resultado: **20 tests, 17 correctos, 2 fallos esperados y 1 omitido**, aproximadamente 14 segundos. Sin fallos nuevos. Registro local `tests/resultado_t03.log`. Los ficheros de registro son evidencia local regenerable, no dependencias de la aplicación.

### Navegador después del cambio

Se ejecutó de nuevo `tests/browser_smoke.js` con Playwright sobre una demo nueva en un puerto libre y SQLite temporal (`el-guiti-t03-browser-...`). El proceso de prueba tenía cierre programado y limpieza de carpeta. Resultado:

```json
{"result":"PASS","views":3,"table":7,"kitchenQuantities":["2","1"],"orders":3,"errors":[]}
```

La PDA envía mesa 7 con Almejas ×2, Croquetas ×1 y Lomo ×1. Se verifica que montaditos está en espera y no se recoge anticipadamente; la primera recogida de cocina conserva la espera; la segunda activa PREPARAR por polling en montaditos y PDA; recoger montaditos elimina la tarjeta. Las tres líneas terminan recogidas. No hubo excepciones JavaScript en las páginas comprobadas. El 404 de favicon continúa porque no existe ese recurso.

## Límites y riesgos pendientes

- Solo se implementa T03 en servidor; no se adelantan validación T04, idempotencia T05, sesiones T14, permisos T17 ni recogida por línea T09/T10.
- Continúan los avisos preexistentes de conexiones SQLite sin cierre explícito. Se dejan visibles y se mantiene la limpieza de T00; la corrección de persistencia sigue pendiente.
- La restricción de archivos no protege las acciones de la API: siguen sin autenticación y `/api/reset` no debe usarse sobre datos reales. No es un despliegue de producción.
- No se han probado PDA físicas, pantallas táctiles reales, red Wi-Fi del restaurante, fallos de alimentación ni carga de siete dispositivos. Se mantiene el alcance del prototipo local.
- No se creó ni abrió `guiti.db` del proyecto. Todas las escrituras de las pruebas fueron temporales.

T01, T02 y T03 quedan cerrados para su alcance. El siguiente ticket pendiente es T04; no se ha iniciado.
