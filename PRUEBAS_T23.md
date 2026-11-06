# T23 — preparación técnica del piloto local

4 de noviembre de 2026. **Preparado y probado en desarrollo; instalación física pendiente.** Por petición del usuario, T23 amplía la preparación de copias/restauración del plan original con diseño de red, ocho dispositivos, seguridad y contingencia. No cierra T24–T26 ni autoriza servicio real.

## 1. Revisión y alcance

Rama `main`, commit de partida `afee98a`, seguimiento `origin/main`. Había cambios de T22 sin commit en PLAN.md, index.html, server.py, tests/browser_pda_cards.js, tests/test_barra.py, PRUEBAS_T22.md y tests/browser_t22.js: se conservaron. No se hizo fetch/pull, commit ni push.

Leídos PLAN.md, REGLAS.md, INSTALACION.md, preparación T21–T26, diseño TPV y arquitectura/código/pruebas actuales. T22 está validado en Chromium, con prueba táctil física pendiente. Las decisiones R01–R18 se mantienen: recogida por línea completa, espera por cocina de la misma visita, activación alcanzada persistente, pausa manual independiente y anulaciones auditadas. La preparación no equivale a cobro.

No se usaron datos reales, no se abrió guiti.db del proyecto, no se instaló Odoo, no se tocó Ágora y no se modificaron router, firewall, DNS, certificados, servicios de Windows ni tareas registradas. Los servidores de prueba solo enlazan a `127.0.0.1`.

## 2. Arquitectura propuesta

Actual: una aplicación Flask, Waitress con ocho hilos, un proceso y un SQLite local (esquema v9). `RLock` y transacciones serializan el negocio; las escrituras verifican sesión, permisos, versión e identificador. Estado operativo por polling cada segundo; historial paginado. Los recibos de comanda y acciones persisten en SQLite. Las consultas no reconcilian ni escriben reglas de preparación.

```mermaid
flowchart LR
  PDA[5 PDA Android · usuarios individuales] -->|Wi-Fi de trabajo · HTTPS 443| TLS[Proxy HTTPS local]
  P[3 clientes · cocina / montaditos / barra] -->|Preferentemente Ethernet · HTTPS 443| TLS
  TLS -->|Loopback · puerto privado| APP[Flask + Waitress · un proceso]
  APP --> DB[(SQLite en SSD local)]
  DB -->|API SQLite backup| BK[Copias verificadas · disco externo]
  BK --> ROT[Copia rotada y desconectada]
  TPV[Futuro TPV · aún sin integración] -. API autenticada y contrato futuro .-> APP
  G[Wi-Fi invitados] --> FW[Firewall · denegar red de trabajo y servidor]
```

Cada pantalla necesita **un navegador y un equipo que lo ejecute**. Tres monitores conectados como duplicado de un escritorio no son tres clientes independientes. Cinco PDA, tres puestos y futuro TPV suman nueve clientes potenciales; el administrador usa acceso separado solo al gestionar. Con los ocho clientes actuales, la hipótesis base es unas ocho lecturas por segundo, además de escrituras/historial. No es una garantía de capacidad.

Servidor, switch y AP por cable; pantallas por Ethernet cuando sea posible. Todos acceden a la misma URL/origen, cambiando `?view=pda`, `?view=cocina`, `?view=montaditos` o `?view=barra`. La vista no concede permisos. No se comparte SQLite por SMB/NAS/Drive: los dispositivos solo usan HTTP(S). La API de backup proporciona instantáneas consistentes; copiar el archivo SQLite activo con herramientas de archivos puede omitir datos o capturar estados inconsistentes, especialmente con WAL. Fundamento: [SQLite Online Backup](https://www.sqlite.org/backup.html), [Python Connection.backup](https://docs.python.org/3.13/library/sqlite3.html#sqlite3.Connection.backup) y [SQLite sobre redes](https://www.sqlite.org/useovernet.html).

**Futuro TPV:** equipo cableado y servicio/identidad propios, sin acceso directo al SQLite de preparación ni contraseña de administrador compartida. El contrato de cuentas/cobros, permisos de integración y envío duradero con IDs se definirá en los tickets TPV. Si hay dos sistemas, la entrega de eventos necesitará cola persistente y consumidores idempotentes; no basta un POST posterior al commit. No hay hoy endpoint financiero, outbox ni sincronización con Ágora. No dimensionar ni desplegar Odoo a partir de esta estimación de preparación.

## 3. Red Wi-Fi/LAN: diseño, no configuración aplicada

Ejemplo **ficticio** que el instalador debe adaptar tras inventariar el router, AP y rangos existentes:

| Segmento | Ejemplo | Política prevista |
| --- | --- | --- |
| Trabajo y preparación | VLAN 40, 192.168.40.0/24; gateway .1; servidor .10 | Permitir clientes autorizados → servidor TCP 443; DNS y hora internos |
| Gestión | VLAN 10 | Solo personal técnico autorizado administra servidor/router/AP |
| Invitados | VLAN 60, 192.168.60.0/24 | Solo salida a Internet/DNS necesarios; denegar trabajo, gestión y servidor, en IPv4 e IPv6 |
| Futuro TPV | Segmento definido con su proveedor | Regla hacia la API concreta únicamente cuando se implemente y pruebe; hoy sin apertura |

IP estable del servidor mediante **reserva DHCP por MAC Ethernet**; documentar concesión, gateway, DNS y excluir conflictos. Una IP manual fuera del pool es alternativa si el instalador la registra correctamente. Las PDA pueden seguir con DHCP. Si se reserva su dirección, tener en cuenta la MAC privada por SSID de Android; no usar la MAC como autenticación de aplicación.

Un SSID distinto por sí solo no aísla invitados. Hacen falta VLAN/subred separada y reglas de firewall/ACL, incluido bloqueo de acceso al propio servidor por su IP y cualquier nombre DNS, sin rutas alternativas/IPv6. El aislamiento entre clientes Wi-Fi no sustituye al filtrado hacia la LAN cableada. Comprobar que el modo «AP/client isolation» de trabajo permite llegar al servidor; bloquear comunicación entre PDA si el equipo lo permite sin impedir ese acceso. El enfoque VLAN + firewall para invitados se corresponde con la [guía de diseño HPE Aruba](https://arubanetworking.hpe.com/assets/tg/AVD_Midsize-Campus-Design-Deploy.pdf); no se ha supuesto que el router del bar soporte estas funciones.

SSID de trabajo exclusivo, WPA2-AES o WPA3 compatible con todos los dispositivos, credencial fuerte fuera del repositorio; desactivar WPS. Sin portal cautivo en trabajo. Elegir bandas/canales tras medir cobertura: preferir 5 GHz donde llegue bien y conservar 2,4 GHz si hace falta, evitando interferencias y repetidores sin cable como base del diseño. No se fija número de AP ni canales sin plano/mediciones. AP y switch deben soportar VLAN si se usa ese diseño. Nada de redirección de puertos, UPnP hacia la aplicación ni publicación en Internet.

DNS interno estable bajo un nombre elegido por el instalador y certificado cuyo SAN coincida con ese nombre. Reservar IP no instala DNS ni HTTPS. Con una CA interna, instalar su confianza en **cada navegador/equipo Android y puesto** y comprobar cadena, nombre y caducidad sin excepciones. Como alternativa, un nombre de dominio controlado y certificado válido, resuelto internamente; no exige publicar la aplicación. Mantener el mismo origen durante el piloto: cambiar host, protocolo o puerto separa cookies y localStorage y puede dejar borradores en el origen anterior.

El backend permanece en loopback. Solo el proxy previsto escucha 443 en la interfaz LAN, con firewall limitado a redes autorizadas. Esa instalación **no está hecha**. El código actual no está configurado para un proxy HTTPS: el control de Origin necesita conocer el esquema/host externos; sin ello rechazaría escrituras legítimas. T24 debe configurar una sola cadena de proxies conocida, conservar host, reenviar protocolo/IP reales y descartar valores proporcionados por el cliente. No activar ProxyFix ni confiar en `X-Forwarded-*` universalmente. [Flask explica la necesidad de limitar los proxies de confianza](https://flask.palletsprojects.com/en/stable/deploying/proxy_fix/); [Waitress documenta las cabeceras reenviadas](https://docs.pylonsproject.org/projects/waitress/en/latest/reverse-proxy.html). Estos ajustes necesitan pruebas de HTTPS/Origin/cookies antes de abrir la LAN.

## 4. Autenticación, permisos y protección de DEMO

| Usuario/rol | Operación permitida actual | Límites |
| --- | --- | --- |
| Cinco camareros individuales, `waiter` | Enviar, pausar, marchar y cerrar visita | No recoger en puestos; anular solo con `can_cancel` |
| `cocina` | Recoger/deshacer cocina | Sin envío ni recogida de otra estación |
| `montaditos` | Recoger/deshacer sus líneas activadas | Espera y pausa bloquean; no marcha ni pausa desde este rol |
| `barra` | Recoger/deshacer producto/ticket e historial de barra | No cocina/montaditos, envío ni cobro |
| `admin` | Administración, auditoría y operaciones autorizadas | Acceso de mantenimiento, no cuenta compartida habitual |

Contraseñas sin valores de producción predeterminados, hash scrypt, sesiones de ocho horas en servidor, cookie HttpOnly/SameSite Strict/Secure por defecto. CSRF y comprobación de Origin en escrituras, recibos persistentes por usuario/ID, control de versión y revocación revalidada dentro de la transacción. Cinco intentos fallidos por usuario/IP bloquean 60 s; no equivale a protección completa frente a ataques distribuidos. El ID de dispositivo es lógico, no una certificación del hardware. Con proxy mal configurado, el rate limit vería la IP del proxy: comprobar IP real durante la instalación.

Los roles limitan **acciones**, pero `/api/state` expone a cualquier usuario autenticado los pendientes de todas las estaciones y revisiones. No es aislamiento de lectura entre camareros/mesas. El historial de mesa es para camarero/admin, el de barra para barra/admin y la auditoría para admin. Código, bases y copias no se publican por HTTP.

El PC debe usar cuenta de servicio sin privilegios de administrador, con ACL sobre datos/copias y sin acceso a otras aplicaciones; proteger el acceso físico, cifrar discos y rotar claves por procedimiento local. Guardar recuperación del disco/CA en custodia separada. No guardar contraseñas, tokens ni formularios de login en logs/capturas. Cambiar usuario en una PDA no borra automáticamente sus borradores: revisar antes de compartirla. Evaluar bloqueo/kiosco y actualizaciones fuera del servicio sin ocultar avisos de conexión.

**DEMO sin login nunca debe publicarse.** Sigue desactivado por defecto, solo `run_demo.py --demo-local`, base temporal y bind loopback; el lanzador rechaza wildcard y direcciones LAN antes de crear SQLite. La aplicación rechaza remoto no loopback, Host no local, Origin distinto, acceso cross-site y cabeceras de proxy. Nunca configurar el proxy de piloto hacia el puerto de DEMO, ni túneles. Un proxy que falsifique una conexión local y elimine todas sus señales no se puede distinguir de un cliente local: el bind y el rechazo de cabeceras son defensa adicional, no permiso para publicar DEMO.

**Defecto confirmado y corregido en T23:** en HTTP real, Waitress eliminaba cabeceras de proxy antes de que la guarda de DEMO las viera. Se reprodujo con seis cabeceras (respuesta 200 en vez de 403). Solo en DEMO, el transporte ahora conserva esas cabeceras sin confiar en ellas ni modificar el entorno; la guarda rechaza `Forwarded` y cualquier `X-Forwarded-*`. El modo normal mantiene el descarte de cabeceras no confiables. Los seis casos reales pasan ahora con 403. Registro antes/después en `capturas/t23/demo-antes.log` y `demo-despues.log`.

## 5. Reconexión, reintentos y reinicio

Prueba nueva `tests/browser_t23.js`: ocho contextos Chromium independientes con login normal (cinco `waiter`, cocina, montaditos y barra), no DEMO. Todos los datos, contraseñas y puertos son exclusivos de prueba. Se envían cinco comandas simultáneas, una por PDA y mesa, y se comprueba la propagación a los tres puestos. Se comprueban además permisos con POST directo.

Se simula corte de red con `setOffline(true)`: se bloquea el envío y se conserva el borrador; reconectar no lo envía automáticamente. Después se pierde deliberadamente la respuesta **tras el commit** de otra comanda; queda pendiente su ID. El proceso servidor se detiene, se comprueba que su puerto ya no responde y se inicia otro proceso sobre el mismo SQLite/puerto, sin reprovisionar usuarios ni revocar sesiones. Recargar la PDA conserva el ID y reintentar recupera la respuesta existente: **16 líneas activas y seis eventos de comanda**, sin duplicar. Los tres puestos reconectan. Un reinicio normal conserva `instance_id` y las sesiones no caducadas.

La misma prueba toma una copia y restaura a otra carpeta. Se reinicia el servidor apuntando a esa copia restaurada, no reemplazando el original: las ocho cookies anteriores reciben 401, el nuevo login de una página que conservaba el estado anterior detecta el cambio de `instance_id` y bloquea escrituras hasta recargar. Tras recarga se ven las 16 líneas esperadas. Cero excepciones JavaScript en el escenario.

No se garantiza operación offline: un timeout de escritura es resultado incierto hasta conciliar/reintentar; nunca reenviar como comanda nueva para «asegurarse». Los recibos protegen la misma base y su historia conservada. **Restaurar una copia antigua pierde la historia posterior al punto de copia:** un ID posterior puede no existir allí. El bloqueo por cambio de instancia vive en memoria del cliente; una recarga completa lo reinicia. No constituye una protección persistente de todos los borradores contra una restauración antigua. Por eso no se devuelve la base restaurada a la red hasta revisar todos los envíos inciertos y comandas en papel y decidir manualmente qué repetir. No se afirma ausencia de pérdidas/duplicados a través de un retroceso de datos no conciliado.

El test de reinicio nuevo es una parada controlada del proceso y pérdida previa de respuesta; no es corte eléctrico, reinicio del sistema operativo ni prueba de durabilidad de SSD. La regresión conserva también las pruebas existentes de respuestas antiguas, timeout, doble toque, reintentos concurrentes y visitas obsoletas. El corte Wi-Fi físico y el arranque tras reinicio del PC siguen pendientes.

## 6. Copias y restauración implementadas

Nuevo `storage_backup.py`, sin dependencias adicionales, importación de servidor, bind de red ni base predeterminada. Se exige una ruta explícita. `backup` usa `sqlite3.Connection.backup()` con conexión de origen de solo lectura y copia por páginas. No activa WAL en la aplicación; la prueba específica usa WAL solo en su base temporal.

Cada copia se crea en una carpeta única dentro de un padre que debe existir. La ausencia de un disco externo/carpeta no se sustituye silenciosamente por una carpeta nueva. No se sobrescribe una copia existente. La marca de copia completa es `manifest.json`, publicada al final; una carpeta sin ella no es una copia verificada. Se comprueban esquema exacto v9, `integrity_check`, `foreign_key_check`, metadatos y exclusión recogido/anulado; se registra SHA-256 del SQLite, esquema, recuentos y huellas de **todas** las tablas, incluidos usuarios, sesiones, visitas, lotes, notas, recibos y auditoría. SHA-256 detecta corrupción/cambios accidentales; no autentica un manifiesto alterado maliciosamente junto a la base. Solo admitir copias custodiadas.

La copia tiene un plazo configurable para el trabajo de backup (30 s por defecto); el timeout cancela bloqueos prolongados. La validación posterior no comparte ese plazo: probar duración con el histórico real antes de fijar el límite de tarea. Ante fallo no se publica una marca válida y se limpian únicamente archivos propios conocidos; no se eliminan copias anteriores. Una terminación forzada puede dejar carpeta incompleta, que debe ignorarse hasta su revisión. No hay purga automática en este ticket.

`verify` comprueba hash, integridad, referencias y contenido contra el manifiesto. `restore` solo acepta una **carpeta de destino nueva**; rechaza cualquier destino existente, incluida la carpeta de datos activa. Verifica de nuevo su copia privada antes de transformarla. Conserva intactos origen y backup y exige misma versión de esquema; no migra durante recuperación. Cambios deliberados en la copia restaurada: elimina sesiones, cambia `instance_id`, incrementa revisión y añade evento `restore` de mantenimiento local. Pedidos, cantidades, recogidas, anulaciones, notas, pausas, activación, visitas, usuarios y recibos deben conservar sus huellas. El cambio de secuencia de eventos es esperado. `restore.json` marca restauración finalizada y documenta sesiones revocadas.

Ejemplo de uso **solo sobre rutas ficticias de prueba preparadas por el operador** (no se ha ejecutado sobre datos del bar):

```powershell
.\.venv\Scripts\python.exe storage_backup.py backup --database C:\prueba\datos\guiti.db --directory E:\copias-prueba
.\.venv\Scripts\python.exe storage_backup.py verify --backup E:\copias-prueba\guiti-IDENTIFICADOR
.\.venv\Scripts\python.exe storage_backup.py restore --backup E:\copias-prueba\guiti-IDENTIFICADOR --destination C:\prueba\restauracion-nueva
```

Los comandos terminan con código 0 y JSON en éxito; error distinto de cero en fallos. Copias/manifiestos contienen información sensible, incluidos hashes de contraseña y sesiones: ACL y cifrado son requisitos de instalación. La herramienta no cifra ni verifica que el volumen elegido sea realmente externo; el responsable debe comprobarlo. La base no incluye el código/catálogo, Python/paquetes, configuración de proxy, certificados/CA, claves del disco ni los borradores de las PDA: conservar esos elementos por separado y con su custodia correspondiente.

### Programación automática preparada, no activada

`prepare_backup_task.ps1` genera XML **deshabilitado**, con rutas absolutas, frecuencia propuesta de cinco minutos, una sola ejecución simultánea y límite de dos minutos. Inicio desde la siguiente medianoche del PC; comprobar zona horaria. No registra/ejecuta tareas, modifica red ni eleva permisos. Exige Python, origen y destino existentes; no sobrescribe una plantilla anterior. La plantilla usa la identidad/SID de quien la genera: sustituirla/revisarla para la cuenta de servicio del servidor. S4U no concede acceso a recursos de red ni resuelve el desbloqueo del disco cifrado; diseñar esos permisos en el equipo destino.

```powershell
powershell -NoProfile -File .\prepare_backup_task.ps1 -Python C:\prueba\.venv\Scripts\python.exe -Database C:\prueba\datos\guiti.db -BackupDirectory E:\copias-prueba -OutputXml C:\prueba\backup-deshabilitado.xml
```

La primera comprobación con los cmdlets de tareas encontró acceso CIM denegado en este entorno. Se sustituyó por generación pura de XML: probado que se puede leer, queda deshabilitado, repite a cinco minutos, evita solapamiento y no sobrescribe. No se solicitó elevación ni se intentó registrar. La **importación/ejecución por Task Scheduler no está validada**: deberá probarse en instalación con la cuenta definitiva. Esquema de referencia: [Microsoft Task Scheduler XML](https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-schema).

Propuesta pendiente de aprobación operativa: copia cada 5 min durante actividad, además de una antes/después de actualizaciones; conservar 24 h de copias cortas, una diaria durante 30 días y una semanal durante 12 semanas. Para borrar/compactar, primero verificar una copia reciente y la rotación externa; la purga aún no está implementada. Dos unidades externas cifradas rotadas, una desconectada/fuera del PC. Una copia en el mismo SSD no cubre su pérdida; un disco siempre conectado no cubre todos los incidentes.

RPO propuesto ≤5 min para fallo de aplicación/SSD **solo si existe copia reciente verificada fuera del SSD**; para pérdida del local depende de la última unidad retirada. RTO objetivo inicial 30 min para preparación con servidor de recambio y configuración disponibles: no medido. Elegir responsable y suplente; revisar al abrir/cerrar el turno última copia válida, espacio y resultado de tarea; alarma/incidencia si pasan 10 min sin copia válida. No hay monitor de alertas instalado: su ausencia y el destino/retención sin confirmar bloquean declarar backup operativo.

### Restauración física comprobable

1. Detener nuevas comandas; avisar a cinco PDA y tres puestos y pasar a papel con secuencia, mesa, visita, hora, productos y recogidas. Conservar los borradores/IDs inciertos, sin borrar almacenamiento ni generar envíos nuevos.
2. Detener el servicio y aislar la URL en la red. Conservar base actual, WAL/SHM si existen, registros y copias; no reemplazar archivos de una base abierta. Registrar la hora de corte y la última copia completa válida.
3. En un directorio de prueba **nuevo**, ejecutar `verify` y `restore`. Si falla hash/integridad/esquema/referencias, usar otra copia custodiada; nunca forzar migración ni ignorar el error.
4. Comprobar `restore.json`, esquema y huellas: pedidos/cantidades, pendientes y recogidos/anulados, comandas/visitas, notas, lotes, pausas y activaciones, recibos y usuarios. Sesiones deben ser cero y la instancia distinta. Arrancar esa copia aislada solo en loopback y contrastar pantallas con informe/papel.
5. Conciliar todas las operaciones posteriores a la copia, incluyendo cada PDA y envío sin respuesta. Registrar decisión por ID y evitar duplicar productos que ya salieron. El historial de preparación no reconstruye datos económicos: el futuro TPV requerirá su propio protocolo coordinado; Ágora no se toca.
6. Revisar credenciales; si hubo incidente de seguridad, rotarlas. Preparar servicio/HTTPS apuntando al destino validado, sin sobrescribir el original, y verificar las ocho autenticaciones nuevas y permisos.
7. Solo tras firmar la conciliación, volver a habilitar el acceso a dispositivos y pedir recarga/login. Revisar borradores antes de reintentar; no borrar datos del navegador a ciegas. Conservar la base anterior en custodia y registrar quién autorizó la vuelta.
8. Hacer una nueva copia verificada y repetir el simulacro con un equipo distinto antes del piloto. Medir tiempos reales y ajustar RPO/RTO. Repetir al menos mensualmente y tras cambios de esquema/configuración.

## 7. Requisitos de servidor y dispositivos

Son **criterios de selección para el piloto**, estimados para preparación, no un benchmark ni una recomendación de marca/compra. No cubren Odoo/TPV ni validan el PC actual.

| Elemento | Mínimo propuesto para comprobar físicamente |
| --- | --- |
| Servidor | CPU de 64 bits con 4 hilos, 8 GB RAM, SSD local de al menos 128 GB; reservar ≥20 GB libres más espacio según histórico/retención. Un proceso de aplicación; no añadir workers sobre SQLite sin revisar el bloqueo |
| Sistema | Windows mantenido con parches y Python compatible, entorno reproducible y cuenta de servicio restringida. Si se elige Windows 11, verificar CPU compatible, TPM/UEFI y requisitos oficiales, no solo RAM |
| Conectividad/energía | Ethernet estable al switch; alimentación fija y SAI para servidor, switch y AP, con apagado controlado probado; no depender de Wi-Fi del servidor ni de una batería sin ensayar |
| Tres puestos | Un cliente independiente por estación, navegador mantenido, RAM ≥4 GB como punto de partida y alimentación continua; Ethernet preferido |
| Monitores | Táctil capacitivo compatible con navegador/OS, mínimo Full HD horizontal; evaluar 24–27 pulgadas a distancia real. 1920×1080, 2560×1440 y 1920×1200 ya probados como viewport en T22; no equivalen a tamaño físico/escala del sistema |
| PDA | Android con soporte de parches del fabricante y Chrome estable compatible, ≥3 GB RAM y almacenamiento libre para navegador, Wi-Fi fiable, batería para turno con margen y base de carga. Probar modelos existentes antes de comprar |
| Entorno | Soportes estables, ventilación y protección apropiada frente a calor, grasa, salpicaduras; comprobar uso con manos húmedas/guantes. No se certifica grado de protección por software |
| Copias | Dos destinos externos cifrados rotables, capacidad calculada con tamaño real del SQLite y retención, y recuperación de claves custodiada |

Contrastar soporte antes de elegir equipos: [requisitos oficiales de Windows 11](https://www.microsoft.com/en-us/windows/windows-11-specifications) y [requisitos del navegador Chrome](https://support.google.com/chrome/a/answer/7100626?hl=es). Los valores superiores propuestos aquí son margen de ingeniería para el piloto, no requisitos publicados por esos fabricantes para El Guiti. Registrar resolución **CSS**, `devicePixelRatio`, zoom y escalado: una pantalla 2560×1440 al 125 % no proporciona ese viewport CSS.

## 8. Checklist de instalación y prueba física — todo pendiente

Registrar responsable, fecha, equipo/versión, resultado y evidencia en cada fila; marcar solo tras ejecutar fuera de servicio real, con pedidos ficticios.

- [ ] Inventario de servidor, cinco Android, tres clientes de preparación, pantallas, router/AP/switch/SAI; revisar soporte, espacio y versión de código/dependencias.
- [ ] Acordar responsables/suplentes, horario de prueba, carta T21 pendiente, retención, RPO/RTO y procedimiento en papel.
- [ ] Preparar cuenta de servicio, carpetas de código/datos/logs/copias separadas, ACL y cifrado; no utilizar run_demo ni la ruta guiti.db predeterminada de server.py como instalación.
- [ ] Implementar y probar el lanzador persistente con ruta explícita, HTTPS/proxy confiable, arranque al iniciar el PC y recuperación controlada (T24); no están instalados en T23.
- [ ] Configurar reserva IP/DNS/certificado y confianza en cada uno de los ocho clientes; verificar URL idéntica, hora correcta y ausencia de excepciones TLS.
- [ ] Aplicar VLAN/SSID/ACL y comprobar desde invitados que no hay acceso por nombre, IP, IPv4/IPv6 ni puertos alternativos; verificar también acceso desde cable de invitados si existe.
- [ ] Confirmar backend solo loopback, sin redirección de puertos; DEMO apagado y nunca usado como upstream. Sin credenciales, API debe devolver 401 y no mostrar pedidos.
- [ ] Crear cinco cuentas personales y tres de estación; limitar can_cancel, probar rechazo de otra estación, CSRF/Origin, cookie Secure, cierre/revocación y auditoría sin contraseñas en logs.
- [ ] Recorrer todo el local con cada Android: cobertura, latencia, roaming entre AP, ahorro de batería, bloqueo/desbloqueo de pantalla y reconexión sin envío automático.
- [ ] Repetir T22 táctil físico: lectura a distancia real, notas completas, mesa/cantidades, último pendiente, toque con manos/guantes, espera/pausa/marcha y deshacer.
- [ ] Cinco PDA envían a la vez, incluyendo misma mesa, producto y visitas obsoletas; contrastar IDs/cantidades en los tres puestos. Registrar latencia visible (objetivo inicial <2 s en red estable; medir percentiles).
- [ ] Cortar Wi-Fi de una PDA antes y después de enviar; conservar borrador e ID, reintentar sin duplicar. Repetir desconexión de AP/cable y mantener contingencia de papel.
- [ ] Reiniciar servicio y PC, comprobar sesiones, pedidos/recogidas/pausas, autoinicio seguro, sincronización y ausencia de reenvíos; probar SAI/apagado con técnico presente.
- [ ] Revisar/importar la plantilla de backup con cuenta definitiva, destino externo y permisos; activarla solo en instalación, verificar dos ejecuciones reales, resultado, espacio y aviso si falta disco/copia reciente.
- [ ] Ejecutar restauración completa a destino nuevo con pérdida simulada de operaciones posteriores, conciliar las ocho pantallas/PDA y medir RTO; no reabrir con envíos inciertos sin resolver.
- [ ] Custodiar copia desconectada, configuración y claves; dejar fuera de Git bases, accesos y copias.
- [ ] Registrar incidencias/resoluciones y obtener aprobación explícita del restaurante antes del piloto supervisado/servicio (T26). TPV/Ágora permanecen fuera de la prueba.

## 9. Pruebas ejecutadas y evidencias

| Prueba | Resultado de desarrollo |
| --- | --- |
| Copia durante escritura HTTP real, con SQLite WAL y varias páginas | PASS, comanda/recibo completos en instantánea |
| Restauración de pedidos, notas, recogidas, anulaciones, visitas, pausa y activación | PASS, huellas conservadas |
| Revocación, revisión, identidad y evento de restauración | PASS |
| Hash alterado, esquema posterior, FK inválida | Rechazados sin publicar restauración |
| Origen inexistente, destino existente y fallo de disco simulado | Rechazados; no sobrescribe ni crea origen vacío |
| SQLite bloqueado / plazo de copia | Timeout controlado sin copia marcada válida |
| CLI backup → verify → restore y códigos de salida | PASS |
| Plantilla Windows deshabilitada, XML legible y sin sobrescritura | PASS; importación/registro/ejecución en Scheduler pendiente |
| DEMO con seis cabeceras de proxy por HTTP real | Fallo reproducido antes; 403 en todos tras corregir |
| Cinco PDA + tres estaciones autenticadas en Chromium | PASS, ocho contextos aislados, identidades distintas |
| Red interrumpida, respuesta perdida tras commit, reinicio de proceso y reintento | PASS, mismo ID, sin duplicados |
| Servidor arrancado sobre copia restaurada | PASS, ocho sesiones rechazadas, 16 líneas conservadas |
| Regresión Python con ResourceWarning como error | 89 tests OK |
| Python optimizado `-O` | 3 pruebas de validación OK |
| Lógica cliente Node | 2 scripts PASS |
| Regresión Chromium real | 12 archivos PASS, incluidos T22 y T23 |

Comandos reproducibles:

```powershell
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -O -W error::ResourceWarning -m unittest discover -s tests -p test_validation.py -v
node tests/client_t16_t20.js
node tests/client_pda_cart.js
node tests/run_browser.js
```

Resultados/capturas locales, excluidos por reglas existentes de Git, en `capturas/t23/`: `backup.log`, `demo-antes.log`, `demo-despues.log`, `regresion-python.log`, `validacion-cliente.log`, `regresion-navegador.log`, `navegador-t23.json`, `barra-autenticada.png` y `restauracion-bloqueada.png`. Chromium instalado 140.0.7339.16; sin descargas. Las excepciones de rollback simulado que aparecen en la regresión Python son intencionadas y la batería termina en OK. Las incidencias iniciales del escenario de prueba se corrigieron antes de la regresión final; no son resultados de hardware físico.

Archivos nuevos de T23: `storage_backup.py`, `prepare_backup_task.ps1`, `tests/test_backup.py`, `tests/browser_t23.js` y este informe. Cambios de T23 sobre archivos existentes: `transport.py`, `run_demo.py`, `security.py`, `tests/test_local_demo.py` y referencias documentales de PLAN.md/INSTALACION.md. Los cambios de T22 siguen separados por alcance en PRUEBAS_T22.md, aunque comparten el árbol sin commit.

**Pendiente físico/operativo:** Android reales, cobertura/roaming e interferencias, separación de invitados, HTTPS y certificados instalados, cuenta/servicio de arranque, reinicio del PC/SAI, Scheduler y alertas ejecutándose, custodia/rotación externas, restauración en otro equipo y conciliación humana tras retroceso. La simulación de ocho navegadores en un PC no valida esos puntos. El futuro TPV no se ha implementado ni probado. T23 cumple la preparación de desarrollo solicitada, con esos pendientes explícitos.
