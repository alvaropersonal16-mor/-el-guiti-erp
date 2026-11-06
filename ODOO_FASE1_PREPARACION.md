# Odoo — fase 1: laboratorio local aislado, solo preparación

**Actualización del piloto:** el usuario autorizó implementar la integración y validarla durante quince minutos, hasta 11:40 CET. Se mantiene El Guiti original y se añadió un puente de laboratorio separado, con datos ficticios, sin módulos nuevos. [Informe actual](PRUEBAS_ODOO_PILOTO.md). Los estados de preparación/parada inferiores son históricos; no usar como autorización para renovar la sesión.

**Estado vigente: Odoo 19 y PostgreSQL 17.11 instalados y arrancados, actualmente PARADOS por espacio.** Dependencias autorizadas resueltas y `pip check` correcto. HTTP/login comprobados; prueba de navegador agotó la espera de inactividad de red y no se completó la validación. Libre C: cayó a **4,8165 GiB**, por debajo de la reserva, aunque el laboratorio ocupa unos 2,25 GiB. No reiniciar ni integrar PDA hasta revisar consumo con informática y recuperar margen. [Informe vigente y parada](ODOO_FASE1_INSTALACION_LOCAL.md). Los estados de bloqueo por paquetes inferiores son históricos.

**Última continuación:** rueda Python de rjsmin autorizada, preparada, instalada y validada. Nuevo bloqueo binario en ofxparse; revisión de metadatos identifica también vobject y docopt como fuentes pendientes. Instalación detenida para consultar el tratamiento conjunto de esos paquetes, sin compiladores. Ver [informe actualizado](ODOO_FASE1_INSTALACION_LOCAL.md). Odoo todavía no operativo; los estados anteriores inferiores son históricos.

## Estado de ejecución — autorización confirmada, instalación parcial

El usuario confirmó la autorización de empresa para el alcance local aislado. Esta confirmación sustituye las indicaciones de autorización pendiente de la preparación inferior. **Odoo aún no está operativo.** Se ha creado el laboratorio y validado Python 3.12.16/venv, pero la comprobación binaria de `rjsmin==1.2.0` falló. Conforme a la instrucción de consultar ante fallos de dependencias, se detuvo antes de descargar Odoo/PostgreSQL o preparar bases/puertos. No se amplía el alcance para compilar o instalar herramientas.

Resultado y siguiente decisión: [ODOO_FASE1_INSTALACION_LOCAL.md](ODOO_FASE1_INSTALACION_LOCAL.md). No se inicia integración PDA.

## Plan vigente — 4 de noviembre de 2026

**Esta sección sustituye la estrategia VPS conservada más abajo como antecedente. No instalar todavía.** Odoo Community 19 + PostgreSQL 17 locales, sin Docker ni servicios Windows. No borrar más archivos, contratar nube, modificar El Guiti, hacer commit ni push.

### Entorno y viabilidad condicional

Comprobación de solo lectura: **13,887 GiB libres en C:**, presupuestados como 13,8; Python 3.13.0 de Laragon y proceso sin elevación. Docker, `pg_ctl` y `psql` no aparecen en PATH; no prueba que no existan en otras carpetas. Rama `main`, commit `afee98a`, conservando cambios T22/T23 existentes.

Propuesta: raíz nueva `C:\Users\Usuario\odoo-spike-local`, fuera del repositorio, con fuentes Odoo sin historial Git completo, binarios ZIP PostgreSQL y entorno Python propio. PostgreSQL permite `initdb` y `pg_ctl start` manuales sin registrar servicios. No utilizar instalador completo, pgAdmin, StackBuilder, WSL, tareas programadas ni cambios persistentes de PATH/registro. Referencias: [Windows](https://www.postgresql.org/download/windows/), [ZIP EDB](https://www.enterprisedb.com/download-postgresql-binaries), [initdb](https://www.postgresql.org/docs/17/app-initdb.html), [pg_ctl](https://www.postgresql.org/docs/17/app-pg-ctl.html).

**Dependencias pendientes:** Odoo exige `rl-renderPM==4.0.3` en Windows para Python >=3.12. PyPI ofrece rueda cp312 pero no se encontró cp313 para el Python actual. No quitar dependencias ni mezclar ruedas incompatibles. Alternativa preferida a revisar con IT: Python 3.12 x64 mantenido, aislado y con pip/venv y todas las ruedas aprobadas. El ZIP embebible no sustituye automáticamente una distribución pip/venv. `rjsmin==1.2.0` tampoco publica rueda Windows en la página consultada; su fallback Python podría empaquetarse y validarse por IT fuera del PC. No instalar compiladores ni forzar versiones.

Fuentes: [requirements Odoo](https://raw.githubusercontent.com/odoo/odoo/19.0/requirements.txt), [rl-renderPM](https://pypi.org/project/rl-renderPM/4.0.3/), [rjsmin](https://pypi.org/project/rjsmin/1.2.0/), [fallback upstream](https://raw.githubusercontent.com/ndparker/rjsmin/1.2.0/setup.py), [Python embebible](https://docs.python.org/3.12/using/windows.html#the-embeddable-package). No se han probado imports ni instalación. No descartar ruedas `abi3` de libsass por no llamarse cp313.

### Presupuesto de disco

**Estimaciones de ingeniería, no tamaños medidos.** Las consultas HEAD a Odoo/EDB fueron bloqueadas por el entorno (WinError 10013), sin descargar contenido. Antes de ejecutar faltan revisión exacta, hashes, tamaños comprimidos/descomprimidos y dependencias cerradas.

| Componente conservado en el laboratorio | GiB estimados |
| --- | ---: |
| Archivo fuente Odoo | 0,35–0,50 |
| ZIP PostgreSQL | 0,25–0,50 |
| Odoo extraído, sin duplicar árbol | 1,10–1,80 |
| PostgreSQL extraído | 0,60–1,20 |
| Entorno virtual y paquetes | 0,30–0,75 |
| Runtime Python y archivo de entrega | 0–0,35 |
| Ruedas offline | 0,10–0,25 |
| Base, catálogos y WAL | 0,20–0,50 |
| Filestore, logs y fixtures | 0,05–0,20 |
| Temporales adicionales de extracción/instalación | 0,20–0,50 |
| Copia opcional, solo si cabe | 0–0,30 |
| **Pico total estimado** | **3,15–6,85** |

13,8 menos 6,85 deja **6,95 GiB**: supera 5, pero queda por debajo del margen preventivo de 7. **No iniciar con esta estimación.** Cerrar primero un pico máximo previsto de **6,5 GiB**, dejando inicialmente unos **7,3 GiB**. No contar con borrar archivos existentes o las descargas del laboratorio para cuadrarlo. Si no cabe, parar sin limpieza adicional ni nube.

Antes de cada operación: espacio libre menos crecimiento máximo pendiente ≥7 GiB; monitorizar durante operaciones largas. A 7 GiB no iniciar más trabajo y parar ordenadamente los procesos propios antes de acercarse a 5. Una lectura no reserva disco frente a otras aplicaciones: IT debe asegurar margen durante el ensayo; si no es posible, no comenzar. No modificar cuotas ni paginación. `max_wal_size` no constituye una cuota rígida.

### Instalación y retirada preparadas, no ejecutadas

El [procedimiento local](infra/guiti-local/README.md) contiene comandos por etapas y retirada. La raíz propuesta no se ha creado ni probado escritura; la consulta ACL del perfil fue denegada. IT debe confirmar permisos y ACL privada para secretos. Capacidad técnica y autorización corporativa son comprobaciones distintas.

1. Obtener aprobación de empresa y cerrar runtime, paquetes, hashes y presupuesto. Presentar comandos definitivos antes de ejecutar.
2. Crear únicamente raíz nueva aprobada; TEMP/TMP/pip propios en consola dedicada. Sin cambios en Laragon o El Guiti.
3. Preparar runtime/venv y ruedas aprobadas, sin compiladores ni omitir dependencias.
4. Inicializar PG manual con SCRAM y rol Odoo sin superusuario. Solo `127.0.0.1:55432`.
5. Inicializar Odoo con `base,point_of_sale,pos_restaurant,l10n_es`, sin demo general, cron, correo o envíos fiscales; web solo `127.0.0.1:18069`.
6. Crear mesa/productos y probar pago manual ficticio de **12,50 €**. Esto valida el TPV básico, no la integración PDA.
7. En paso posterior, preparar adaptador externo y El Guiti autenticado con SQLite ficticio, solo `127.0.0.1:18876`. Consultas a ambos por loopback, sin nube, webhook externo, claves en la PDA o cambios funcionales en El Guiti. El adaptador aún no existe.
8. Verificar impagados, anulaciones parciales, comandas sucesivas, concurrencia, reinicios y restauración.

No configurar firewall LAN, NAT, túneles ni acceso desde PDA física. No se ha iniciado ninguna escucha. PDF, impresoras, datáfono e intercambio fiscal quedan fuera de la primera instalación.

Parada futura: identificar procesos propios, cerrar sus consolas, parar **solo** el clúster propio con `pg_ctl -D <pgdata-propio> -m fast -w stop` y comprobar liberación de puertos. No matar procesos globalmente por nombre. Retirada futura: autorización y verificación de la ruta absoluta exacta, sin enlaces, antes de eliminar únicamente la raíz creada del laboratorio. No borrar nada ahora ni desinstalar componentes compartidos. Cerrar la consola descarta sus variables temporales.

Copia opcional dentro del presupuesto: PostgreSQL + filestore + versiones. El backup SQLite T23 no respalda Odoo. Restaurar en destino nuevo cuando haya espacio antes de declarar la copia válida; todavía no probado.

### Prueba ficticia y resultados de esta revisión

Siguen vigentes las secciones históricas **6 y 7** de abajo para fixtures y criterios, además de D1–D4/E1–E6 de PLAN_TPV.md. Dos Croquetas ×3,50 €, un Montadito de lomo ×2,50 € y dos Cortados ×1,50 € suman **12,50 €**. Comanda sucesiva de un Cortado: **14,00 €**. Anular una Croqueta de la primera comanda: **9,00 €**. Impago no se convierte en pago ni cancelación automática; cobro no retira preparación. El retorno económico inicial se observa en el almacén del adaptador, sin modificar el modelo de El Guiti.

Revisados preparación anterior, PLAN.md, PLAN_TPV.md y TPV_01_ODOO.md. Realizados inventario de solo lectura y consulta de fuentes oficiales. **No realizados:** descargas de software, resolución completa de dependencias, instalación, servicios, puertos, Odoo/PG, pago/API/PDA integrada, backup/restauración o retirada. T22/T23 no son pruebas de Odoo. La revisión documental no requiere arrancar El Guiti ni repetir regresión. Verificar diferencias, aritmética y hashes de archivos rastreados antes/después; sin commit ni push.

### Solicitud de autorización a la empresa — pendiente

No se ha contactado a terceros. Texto preparado para el responsable de informática con capacidad de autorizar este PC:

> Solicito autorización para probar Odoo Community 19 y PostgreSQL 17 con datos exclusivamente ficticios en `C:\Users\Usuario\odoo-spike-local`. Fuentes/binarios aprobados y runtime Python compatible aislado, sin Docker, WSL, servicios, compiladores ni cambios PATH/registro. IT debe validar fuentes, licencias, análisis de ejecutables, runtime/ruedas y permisos. Solo loopback 127.0.0.1 en 55432 y 18069; posteriormente 18876 para El Guiti de laboratorio autenticado. Sin acceso LAN/Internet entrante, datos reales ni cambios en otros programas. Pico máximo previsto 6,5 GiB, umbral preventivo 7 GiB libres y mínimo 5 GiB. Si no puede mantenerse el margen, no se iniciará. Solicito confirmar alcance, responsable y restricciones. La retirada se limitará a procesos y carpeta propios, previa autorización.

**Falta aprobación corporativa.** No enviar credenciales. La conformidad personal no sustituye la autorización de empresa. Tras aprobación y cierre de paquetes/espacio se presentarán los pasos definitivos antes de ejecutar. La orden actual sigue siendo **no instalar todavía**.

---

## Antecedente histórico — estrategia VPS retirada

**El texto siguiente conserva la preparación anterior. Sus requisitos VPS, precios, instrucciones cloud y estado de autorización ya no son el plan vigente.** Las reglas funcionales, licencias y fixture siguen como referencia; la instalación será la descrita arriba. No contratar ni ejecutar las plantillas cloud.

4 de noviembre de 2026. **Estrategia sustituida por petición del usuario: Odoo Community 19 y PostgreSQL se ensayarán en un VPS Linux, nunca en este ordenador de empresa.** Solo documentación y plantillas: no hay contratación, instalación, descarga de imágenes, solicitud de credenciales, publicación de puertos ni pruebas contra Odoo. Sin Ágora, datos reales, commit ni push. La propuesta anterior de instalación local y su solicitud de autorización quedan retiradas, no pendientes.

## 1. Dirección y documentos revisados

Revisados PLAN.md, PLAN_TPV.md y TPV_01_ODOO.md, así como el estado actual de código y las revisiones T22/T23. Rama `main`, commit `afee98a`; siguen presentes todos los cambios sin commit de T22/T23. Este documento es nuevo y no sustituye ni sobrescribe esos cambios. No se ha hecho fetch/pull.

La instrucción actual fija el objetivo: **El Guiti conserva PDA y preparación; Odoo debe gestionar TPV, cobros, caja, facturación, estadísticas y administración.** Se vuelve a evaluar P1 (cuenta principal en Odoo). La recomendación anterior de P2, con cobro propio en El Guiti, queda como antecedente, no como decisión vigente. El modelo SQLite de `spike_tpv01` y sus 29 tests no demuestran integración con Odoo ni se presentan como resultados de esta fase.

Rigen las decisiones D1–D4 y E1–E6 de PLAN_TPV.md. Las reglas A/B/C siguen siendo provisionales según ese documento. No se relajarán para hacer pasar el prototipo. Preparación, entrega, cobro y facturación siguen siendo dimensiones distintas.

## 2. Requisitos del VPS y prohibición de instalación local

El ordenador pertenece a la empresa. **No se instalarán en él Odoo, PostgreSQL, Docker, WSL ni herramientas adicionales para este ensayo.** Su inspección anterior (Windows 10, 16 GB, 6,49 GiB libres) queda como antecedente en `capturas/odoo-fase1/entorno.json`, no como requisito de liberar espacio o autorización pendiente de instalar. El laboratorio se alojará en un VPS Linux separado.

Dimensionamiento propuesto de ingeniería para pocos usuarios y datos ficticios, no un requisito oficial ni una garantía de producción:

| Recurso | Mínimo de ensayo | Recomendado para evitar falta de margen |
| --- | --- | --- |
| CPU | 2 vCPU compartidas x86-64 | 4 vCPU x86-64 |
| RAM | 4 GB | 8 GB |
| Disco | 40 GB SSD/NVMe, vigilando imágenes/logs/copias | 60–80 GB o más, con al menos 15 GB libres tras instalar |
| Sistema | Ubuntu Server 24.04 LTS de 64 bits con parches | Igual, imagen limpia y región UE próxima a España |
| Software solo en VPS | Docker Engine mantenido y plugin Compose v2 | Imágenes fijadas por digest y actualizaciones ensayadas |
| Red | Conectividad saliente y una IP pública para el proxy | Firewall perimetral compatible con el proveedor; no balanceador ni base gestionada necesarios |

La RAM de 4 GB es el mínimo de laboratorio, no una estimación para todo el bar/Odoo en producción. Solo un proceso Odoo de prueba (`workers=0`), sin correo, cron, IAP ni envíos fiscales. El navegador corre en el equipo del probador, no necesita escritorio gráfico en el VPS. Docker Engine se instalaría únicamente en Linux tras autorizar despliegue: [documentación oficial para Ubuntu](https://docs.docker.com/engine/install/ubuntu/). Este paquete no instala nada.

## 3. Proveedores, presupuesto y arquitectura preparada

### Precios oficiales comprobados el 4 de noviembre de 2026

Se comparan **dos proveedores**. No se ha iniciado pedido ni sesión, ni solicitado datos de pago. Son servidores autogestionados; soporte de administración Odoo no incluido.

| Proveedor y plan | CPU / RAM / disco | Precio publicado | Ventaja y límite para esta prueba |
| --- | --- | --- | --- |
| OVHcloud VPS-1, gama comercial «2027» | 2 vCores / 4 GB / 40 GB NVMe | **Desde 3,81 €/mes + IVA; 4,61 € IVA incluido** | Entrada económica; cubre el mínimo y deja poco margen de disco/RAM |
| OVHcloud VPS-2, misma gama | 4 vCores / 8 GB / 75 GB NVMe | **Desde 7,21 €/mes + IVA; 8,72 € IVA incluido** | Configuración recomendada por recursos; comprobar precio mensual sin compromiso |
| DigitalOcean Basic Regular | 2 vCPU / 4 GiB / 80 GiB SSD | **24 USD/mes**, 0,03571 USD/h como referencia | Mínimo suficiente con más disco y facturación por uso; mayor coste |
| DigitalOcean Basic Regular | 4 vCPU / 8 GiB / 160 GiB SSD | **48 USD/mes**, 0,07143 USD/h como referencia | Recursos recomendados, coste superior para un ensayo pequeño |

Fuentes: [OVHcloud España: tabla de VPS](https://www.ovhcloud.com/es-es/vps/) y [DigitalOcean: tabla de Basic Droplets](https://www.digitalocean.com/pricing/droplets). La denominación «2027» es la que muestra hoy OVHcloud, no la fecha de este informe. Las cifras de DigitalOcean se mantienen en USD, sin conversión ni impuestos supuestos; comprobar IVA, moneda y región en la oferta final.

**El «desde» de OVHcloud no acredita un contrato de un solo mes a ese precio.** El configurador no devolvió una oferta final verificable sin interacción/contratación. Comprobar compromiso, renovación, localización, IPv4 y extras antes de decidir; no utilizar una promoción de 12/24 meses como si fuera pago mensual cancelable. [Configurador oficial VPS-2](https://www.ovhcloud.com/es-es/vps/configurator/?planCode=vps-2027-model2). OVHcloud indica copia diaria incluida en esa gama, pero no sustituye una copia coordinada PostgreSQL/filestore.

**Preferencia provisional:** OVHcloud VPS-2 si la oferta mensual sin permanencia encaja en el presupuesto final; para un ensayo de días, DigitalOcean Basic 4 GiB permite coste proporcional más claro. DigitalOcean documenta cobro por segundo con mínimo y tope mensual para estos planes agrupados; conserva facturación al apagar y la termina al destruir el Droplet. A su tarifa de referencia, siete días del plan de 24 USD serían aproximadamente **6 USD antes de impuestos/extras**, sin dejar después recursos cobrables. [Condiciones oficiales de facturación](https://docs.digitalocean.com/products/droplets/details/pricing/).

### Estimación mensual, no presupuesto contratado

- **OVHcloud 8 GB:** referencia anunciada 8,72 € con IVA, más una provisión orientativa de 3–5 € para guardar copias ficticias fuera del VPS si no hay destino autorizado existente. Reservar **15–20 €/mes** para el laboratorio, condicionado a confirmar la tarifa sin compromiso, impuestos/extras y destino de copia; no es una oferta garantizada. Si el pedido supera ese margen, revisar antes de contratar.
- **DigitalOcean 4 GiB:** **24 USD/mes antes de impuestos**, más copias si se contratan; con una provisión orientativa de 3–5 USD, **27–29 USD/mes antes de impuestos**. La opción de 8 GiB sería **51–53 USD/mes antes de impuestos** con esa misma provisión. No convertir dólares a euros con un tipo no verificado.
- Dominio/subdominio autorizado existente: sin incremento de registro si se puede reutilizar. Un dominio nuevo se presupuestaría aparte; no se compra ni se pide ahora. Certificado ACME sin tarifa de licencia; tampoco Odoo Community, PostgreSQL o Docker Engine añaden licencia de aplicación. El tiempo de administración, posibles servicios externos, backups del proveedor, snapshots, discos/IP separados y excesos no se dan por gratuitos.

La provisión de copias es una **estimación de margen**, no una tarifa verificada de almacenamiento ni un servicio contratado. Poner alertas de gasto y fecha de fin al desplegar; una alerta no es un corte automático del cobro. No contratar Enterprise, IoT, bases gestionadas, paneles de pago ni servicios fiscales para esta prueba mínima.

### Instalación aislada y reproducibilidad

Preparado el paquete [`infra/guiti-vps/`](infra/guiti-vps/README.md): Compose, configuración Odoo sin secretos, inicialización del rol PostgreSQL, lanzador que lee secretos desde archivos, proxy Nginx TLS y revisión estructural sin red. **No se ha ejecutado Docker.** Los digest de imagen, dominio, certificado e IP permitidas están pendientes y las referencias de ejemplo no permiten declarar un despliegue listo.

```mermaid
flowchart LR
  A[Adaptador separado · lado local] -->|Consulta API local autenticada| LOCAL[El Guiti de prueba · equipo autorizado]
  A -->|Conexión saliente HTTPS 443| EDGE[Proxy TLS VPS · IP permitida]
  B[Navegador del probador] -->|HTTPS 443| EDGE
  EDGE -->|Red Docker interna| O[Odoo Community 19]
  O -->|Red Docker privada| PG[(PostgreSQL 17)]
  O -. respuesta a consulta del adaptador .-> A
```

Solo el proxy podría publicar 443 **en el futuro VPS**. PostgreSQL y Odoo no tienen puertos de host; tampoco se publican 8069 ni 8072. La instancia de El Guiti no se publica, no se abre NAT en el router y no se usa túnel inverso. No se inicia ahora ni siquiera un servidor de prueba local. El adaptador se ejecutaría en un equipo autorizado (personal/laboratorio, o empresa solo con su autorización), con Python ya disponible si procede; no necesita instalar Odoo/PostgreSQL en él.

### Seguridad prevista, aún sin aplicar

- Firewall del proveedor y filtrado del host: SSH 22 solo desde IP administrativa; HTTPS 443 solo desde las IP públicas de ensayo y administración; resto denegado, también IPv6. No confiar exclusivamente en UFW: las publicaciones Docker tienen reglas propias. [Docker y firewall](https://docs.docker.com/engine/network/packet-filtering-firewalls/).
- HTTPS con dominio autorizado y certificado válido por DNS-01; no se necesita abrir 80. Certificados/renovación pendientes, sin pedir credenciales ni desactivar verificación TLS. El proxy rechaza el gestor de bases y sustituye cabeceras de IP/protocolo/host. La cookie Secure debe comprobarse en ejecución.
- Cuenta nominal SSH por clave, sin login root remoto ni contraseñas SSH; MFA en el panel del proveedor y administración Odoo separada de cajero/puente. PostgreSQL usa un rol de aplicación no superusuario y secreto de administración distinto.
- Secretos generados después en el VPS y guardados fuera del repositorio, en `/etc/el-guiti-lab/secrets/`, montados solo donde se necesitan. La plantilla de imágenes contiene rutas/digests, no contraseñas. Revisar UID/GID/permisos al fijar imágenes; Compose secrets no es una bóveda cifrada.
- Redes internas para base y aplicación, sin salida directa de Odoo a servicios fiscales/correo/IAP. Cron deshabilitado. Solo datos, pagos y certificados de empresa ficticia del laboratorio; ninguna base o copia real de El Guiti se sube al VPS.

El [runbook técnico](infra/guiti-vps/README.md) detalla bootstrap sin gestor público, permisos, pruebas pendientes, copia coordinada, parada y baja. El código Odoo se toma de la imagen oficial; los módulos propios se limitarán a `addons-spike` cuando se autorice desarrollarlos. No se ha implementado ni activado el puente.


## 4. Versión, módulos, licencias y España

Se propone **19.0 para reproducir los riesgos ya estudiados y probar un alcance conocido**, no porque sea la versión más reciente. La fuente pública declara 19.0 FINAL, Python mínimo 3.10, límite superior declarado 3.14 y PostgreSQL mínimo 13. El entorno Python queda dentro de la imagen oficial Linux; PostgreSQL 17 se ejecuta en otro contenedor. No se resuelven dependencias Odoo en Windows. [Constantes oficiales 19.0](https://raw.githubusercontent.com/odoo/odoo/19.0/odoo/release.py).

También existe una rama pública **20.0 FINAL**, con mínimo Python 3.12 y PostgreSQL 16. No se confundirán los resultados de 19 con 20 ni se elegirá `master`/`latest`. Antes de una implantación definitiva habrá que decidir versión mantenida y repetir las pruebas sobre esa versión. [Constantes oficiales 20.0](https://raw.githubusercontent.com/odoo/odoo/20.0/odoo/release.py). Tras autorizar la descarga se registrarán commit, parche de PostgreSQL, fuentes/checksums y dependencias resueltas; ahora no existe un lock de instalación ejecutado.

Los siguientes módulos están en el repositorio público 19.0 y sus manifiestos declaran LGPL-3:

| Módulo | Uso previsto | Fuente oficial |
| --- | --- | --- |
| `point_of_sale` | TPV, pagos, sesiones de caja e informes POS | [Manifiesto](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/point_of_sale/__manifest__.py) |
| `pos_restaurant` | Plano, mesa, cuenta y división restaurante | [Manifiesto](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/pos_restaurant/__manifest__.py) |
| `account` | Facturas y pagos; no presupone toda la contabilidad avanzada Enterprise | [Manifiesto](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/account/__manifest__.py) |
| `l10n_es` | Plan contable, impuestos y posiciones fiscales españolas | [Manifiesto](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/l10n_es/__manifest__.py) |
| `certificate` | Dependencia para gestionar certificados | [Manifiesto](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/certificate/__manifest__.py) |
| `l10n_es_edi_verifactu` | Registros VeriFactu de facturación | [Manifiesto](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/l10n_es_edi_verifactu/__manifest__.py) |
| `l10n_es_edi_verifactu_pos` | VeriFactu para POS; depende de los dos módulos indicados en su manifiesto | [Manifiesto](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/l10n_es_edi_verifactu_pos/__manifest__.py) |
| `rpc` | API, incluida ruta JSON-2 en el código público | [Manifiesto](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/rpc/__manifest__.py) |

Las dependencias transitivas se resolverán con Odoo, no copiando módulos a mano. Primero TPV/restaurante/cuentas en una base ficticia sin intercambio fiscal; después la capa española/VeriFactu en una copia controlada, antes de registrar pagos fiscales del ensayo. La existencia y licencia de los manifiestos **no prueba** que su instalación conjunta, UI y todas las funciones deseadas funcionen en Community. Tampoco demuestra disponibilidad gratuita de hardware IoT, servicios externos, soporte o informes avanzados. No se necesita comprar Enterprise para intentar este ensayo; cualquier función comercial necesaria que aparezca se documentará antes de contratar nada. PostgreSQL tiene su [licencia propia permisiva](https://www.postgresql.org/about/licence/).

La [documentación española de Odoo](https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations/spain.html) describe VeriFactu y su entorno de prueba. No basta instalar `l10n_es` para declarar cumplimiento fiscal. Deben comprobarse versión exacta, declaración responsable correspondiente, impuestos, numeración, rectificativas, XML y funcionamiento de POS con el asesor antes de uso real. No se presupone régimen territorial ni tipos fiscales del restaurante. [AEAT: declaración responsable](https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/preguntas-frecuentes/certificacion-sistemas-informaticos-declaracion-responsable.html).

En esta fase se propone **cero envíos fiscales externos**, incluso a pruebas, y ningún certificado real. Se examinará primero configuración, generación local y cron de envío, manteniendo desactivados envíos automáticos. Usar el entorno externo de pruebas de la AEAT exigiría otro paso explícito y credenciales de prueba adecuadas; no se marcará como validado sin ejecutarlo. Referencia: [portal técnico AEAT](https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/informacion-tecnica.html).

Los anuncios de aplazamiento recogidos en PLAN_TPV.md no se toman como normativa validada para la integración. Las fuentes oficiales consultadas siguen mostrando referencias a 2027; esta fase no fija una fecha fiscal aplicable al bar ni utiliza un posible aplazamiento para justificar producción. [AEAT: cuestiones generales](https://www3.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/preguntas-frecuentes/cuestiones-generales-objeto.html).

## 5. Puente experimental sin modificar El Guiti

La aplicación actual no guarda precios, impuestos, cuentas ni estados de pago y no ofrece un endpoint para registrar un cobro. No se añadirá uno en esta preparación. Tampoco se usará recoger/anular/cerrar visita para fingir sincronización económica.

En el ensayo, un proceso de adaptador separado leerá las comandas de una instancia temporal de El Guiti mediante su API autenticada, con paginación/historial para no depender solo de pendientes. Resolverá los tres productos ficticios a IDs Odoo y añadirá cargos por API a la cuenta Odoo de la visita. Odoo será autoridad de catálogo/precio/impuesto del ensayo. El mapeo usará los IDs estables de `catalog.py`; las líneas actuales exponen nombre, por lo que la fixture tendrá un mapa explícito e inequívoco. Ese mapa restringido no resuelve renombrados/productos históricos para producción.

El adaptador estará del lado local, consultará la API de El Guiti por loopback y abrirá HTTPS saliente hacia el VPS. Leerá después de Odoo los pagos y cambios mediante consultas salientes con cursor, recibos persistentes y reintentos con el mismo ID; no habrá webhook ni conexión nueva iniciada desde la nube hacia el bar. Las respuestas vuelven por la conexión solicitada. No se publicará El Guiti ni se cambiará CORS o el JavaScript de la PDA para colocar allí una clave Odoo. Si la IP de salida cambia, se revisará la lista permitida, sin abrir acceso a todas las IP como solución automática. El uso de un equipo corporativo para ejecutar el adaptador requiere su autorización; no se instala ni se ejecuta ahora.

Identificadores a preservar: instancia, visita, mesa, comanda, línea y operación; correspondencias a mesa, pedido, línea y pago Odoo. El UUID Odoo ayuda, pero se comprobarán reintentos y conflictos: `sync_from_ui` permite reescribir borradores, por lo que no es una API de «añadir sin conflicto» garantizada. Se probará con el TPV abierto para detectar una sobrescritura desde su caché. Para la prueba se podrá crear un módulo mínimo **solo en addons-spike**, con recibos/referencias únicas y operaciones transaccionales; no se tocará el núcleo de Odoo ni código funcional de El Guiti.

JSON-2 tiene implementación pública con autenticación bearer en [el controlador oficial](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/rpc/controllers/json2.py). La documentación de API menciona planes comerciales Custom: no se trasladará esa condición sin más a un Community autoalojado; se comprobará autenticación/permisos en la instancia instalada. No se enviará una clave técnica al JavaScript de la PDA. No se construirá una nueva integración sobre RPC antiguo sin revisar su deprecación. [Documentación JSON-2](https://www.odoo.com/documentation/19.0/developer/reference/external_api.html).

El retorno de un cobro se guardará en el **almacén de observación del adaptador**, asociado a los IDs originales, para comparar Odoo y El Guiti sin modificar su modelo. Debe incluir identificador/estado/importe/moneda del pago y no retirar productos de las pantallas. Esta comprobación no equivale a una integración funcional instalada en El Guiti; autorizar el cambio posterior de esquema/API será otra fase.

Límite crítico: leer comandas después de enviarlas no garantiza cargo inmediato atómico entre SQLite y PostgreSQL. La aplicación actual seguirá confirmando preparación aunque el puente esté caído. La fase siguiente necesitará persistir el evento de salida junto con la comanda y definir su confirmación económica; no se simulará esa garantía con polling. Mientras no se resuelva, el puente sirve para ensayar y medir, no para cobrar en servicio.

## 6. Prueba mínima diseñada, con precios ficticios

Empresa «LAB GUITI — SIN VALIDEZ FISCAL», moneda EUR, mesa `LAB-01` vinculada a mesa 1 de la instancia temporal; una sala, un TPV y una sesión de caja. Usuario cajero y usuario técnico separados. Sin clientes identificables ni banco/datáfono real. Pago manual «Efectivo LAB», no terminal externo.

| Producto existente de la PDA | Cantidad de primera comanda | Precio unitario bruto ficticio | Total bruto |
| --- | --- | --- | --- |
| Croquetas | 2 | 3,50 € | 7,00 € |
| Montadito de lomo (Solo) | 1 | 2,50 € | 2,50 € |
| Cortado | 2 | 1,50 € | 3,00 € |
| Total | | | **12,50 €** |

Los precios no son la carta real. Se configurará un impuesto **exclusivo de laboratorio**, por ejemplo 10 % incluido, sin atribuirlo al restaurante; base/cuota y redondeo se tomarán y contrastarán en Odoo. Los importes de intercambio se expresarán en céntimos con conversión decimal explícita. También se comprobará redondeo por línea frente a global; no dar por buena una conversión con float.

Secuencia después de autorizar instalación/arranque:

1. Crear los tres productos, precios, impuesto LAB, sala y mesa; abrir caja ficticia con fondo documentado.
2. Enviar desde la PDA original las cinco unidades de la primera comanda a mesa 1; conservar ID de envío y líneas. Comprobar cocina, espera de montadito y ticket de barra sin alterar sus reglas.
3. El adaptador registra la comanda en Odoo; abrir la cuenta de LAB-01 en el TPV y verificar cinco unidades, notas, IDs y **12,50 €**, antes de recoger nada. Cualquier respuesta perdida debe recuperarse con los mismos IDs.
4. Cobrar los 12,50 € con Efectivo LAB desde el TPV Odoo, guardar ID de pago, ticket/estado y variación de caja. No crear ni cobrar el pago desde El Guiti.
5. Consultar/sincronizar el resultado al almacén del adaptador. Comprobar un solo recibo de pago y que las líneas de preparación que no se recogieron siguen pendientes.
6. Consultar ventas/caja e informe disponible en Community y generar el documento de prueba permitido por la configuración. PDF, impresión física y fiscalidad externa se anotarán como no ejecutados si requieren componentes/hardware aún no autorizados.
7. Cerrar/reabrir navegador y reiniciar ambos procesos de ensayo; recuperar cuenta/pagos/IDs sin cobro duplicado. Parar procesos y comprobar cierre de sus puertos.

Todos estos pasos contra Odoo están **NO EJECUTADOS**. No se ha presentado una simulación como ticket real de Odoo.

## 7. Casos prioritarios y riesgos comprobados por lectura

| Caso | Criterio que debe cumplir | Estado actual |
| --- | --- | --- |
| Comanda sucesiva, cuenta abierta | Añadir un Cortado de 1,50 €: misma cuenta, total 14,00 €, sin reescribir lo anterior | Diseñado, no ejecutado |
| Cambio de precio después del primer envío | Mantener el precio de cada cargo ya confirmado y aplicar el nuevo solo a comandas posteriores | Diseñado, no ejecutado |
| Comanda después de pagar | Nueva cuenta/pedido en la misma visita; el pago anterior queda intacto | Diseñado, no ejecutado |
| Cliente se marcha sin pagar | Sin pago ficticio ni cancelación automática; cuenta pendiente de resolución, ligada a visita antigua, con mesa reutilizable por otra visita | Riesgo identificado en fuente, no ejecutado |
| Cierre de caja con impagado | No cobrar/cancelar para forzar cierre; comprobar tratamiento contable y persistencia autorizada de la incidencia | Riesgo identificado en fuente, no ejecutado |
| Anular 1 de 2 Croquetas antes del pago | Ajuste de −3,50 €, saldo 9,00 € sobre la primera comanda; conservar cargo original, motivo y usuario | Riesgo de edición en fuente, no ejecutado |
| Anulación de servido o cobrado | Encargado/admin, ajuste/devolución/rectificativa según estado, unidades e importe acotados, vínculo original | Diseñado, no ejecutado |
| Devolución parcial después del cobro | Pedido/devolución enlazados; no superar cantidad cobrada, no duplicar al repetir y vincular al pago según regla B provisional | Riesgo pendiente, no ejecutado |
| Cobro parcial y nueva comanda | Conservar pagos, sumar cargos y mostrar saldo correcto sin cerrar prematuramente | Diseñado, no ejecutado |
| Dos PDA/cajero concurrentes o respuesta perdida | No perder líneas, sobrescribir precio ni repetir cargo/pago; conflictos visibles | Diseñado, no ejecutado |
| Caída de Odoo o del puente | Cola/recibo recuperable en el ensayo; no marcar como cobrado por timeout ni confundir con recogida | Diseñado, no ejecutado |

En la fuente 19.0 de [`pos_restaurant/models/pos_order.py`](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/pos_restaurant/models/pos_order.py), `_get_open_order` puede localizar borradores por mesa/configuración además de UUID. Esto respalda el riesgo de mezclar visitas: debe probarse, no darse por resuelto. En [`point_of_sale/models/pos_session.py`](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/point_of_sale/models/pos_session.py) hay controles que bloquean el cierre con pedidos borrador.

La fuente [`point_of_sale/models/pos_order.py`](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/point_of_sale/models/pos_order.py) permite actualizar borradores, contiene edición de cantidad con seguimiento opcional, referencias a línea reembolsada y UUID único. El límite de cantidad de devolución aparece en un `onchange` en el código leído: falta verificar su imposición por servidor y concurrencia, además del enlace al pago. **Son riesgos por inspección, no fallos reproducidos en una instancia.**

Si los casos fallan, se documentará el mínimo módulo Odoo que necesiten, con estimación y nueva autorización de fase, manteniendo Odoo como dueño económico. No se cambiará a caja propia en El Guiti ni se reemplazarán nuestras pantallas por decisión implícita. Los AC-1 a AC-67 anteriores siguen como matriz ampliada pendiente; esta primera prueba pequeña no los cierra todos.

## 8. Fases pequeñas y entregables

| Paso | Entregable verificable | Estado/condición |
| --- | --- | --- |
| 1A — preparación VPS | Requisitos, comparación de dos proveedores, plantillas y conexión saliente | Hecho como documentación; sin credenciales ni contratación |
| 1B — elección y despliegue | Presupuesto final sin compromiso, región UE, recursos creados, Docker/TLS/firewall y módulos | Pendiente de autorización futura; nada instalado en el PC |
| 1C — TPV básico | Mesa y productos ficticios, cuenta de 12,50 €, pago, caja/informe y reinicio | Pendiente de VPS autorizado y accesible solo a probadores |
| 1D — puente de ensayo | PDA original → Odoo y lectura saliente del pago al almacén de observación | Pendiente; sin endpoint financiero ni cambios funcionales en El Guiti |
| 1E — casos difíciles | Impagados, anulaciones parciales, comandas sucesivas, conflictos y recuperación | Pendiente; no relajar D1–D4/E1–E6 para pasar |
| 2 — integración funcional | Catálogo/precios, outbox/inbox, estados/permisos y cambios mínimos propuestos | Requiere evaluar la fase 1 y otra autorización |

## 9. Parada, eliminación y fin de coste

El VPS no se contrata como recurso permanente del bar. Fijar fecha de fin del ensayo. Antes de eliminar, detener el adaptador y Odoo, exportar y verificar **PostgreSQL junto con filestore y manifiesto de versiones** a un destino independiente autorizado; no basta la herramienta SQLite de T23. Datos de laboratorio únicamente. Restaurar en destino nuevo antes de declarar el backup válido.

Parar contenedores o apagar el VPS **no significa dejar de pagar**. `docker compose stop` conserva volúmenes; `down` también los conserva por defecto. Solo eliminar volúmenes del proyecto tras verificar nombres y aceptar la pérdida; no utilizar limpieza global sobre otros proyectos.

En DigitalOcean, destruir el Droplet y revisar por separado snapshots, backups, discos e IP reservadas que puedan seguir cobrando. [Guía oficial de destrucción](https://docs.digitalocean.com/products/droplets/how-to/destroy/). En OVHcloud, solicitar la baja del servicio y confirmar fecha efectiva/fin de renovación según el compromiso contratado; no suponer devolución proporcional por una semana. [Guía oficial de baja](https://docs.ovhcloud.com/es/guides/account-and-service-management/managing-billing-payments-and-services/how-to-cancel-services).

Revisar extras y factura final, retirar DNS del laboratorio, revocar cuentas/tokens/SSH del ensayo y suprimir las copias que no se retengan. No eliminar dominios o recursos ajenos reutilizados. **No hay ningún VPS creado, apagado, eliminado ni facturado por esta preparación.**

## 10. Comprobaciones realizadas y límites

Se preservaron la prueba ficticia de **12,50 €**, sus variantes de **14,00 €** por comanda sucesiva y **9,00 €** al anular una Croqueta de la primera comanda, y las reglas de impagados/anulaciones/visitas anteriores. El retorno económico se diseña como lectura del adaptador, sin webhook entrante al local, y sin confundir cobro con recogida.

Verificados precios publicados y política de facturación en webs oficiales, estructura del Compose con biblioteca estándar, sintaxis del lanzador Python y del script shell, y ausencia de cambios en archivos rastreados de código. El paquete requiere perfil `lab`, imágenes explícitas, secretos externos y sustitución de dominio/IP ficticios. Evidencia local en `capturas/odoo-vps/`.

**No ejecutados:** `docker compose config` contra el motor, descarga/inspección de imágenes, `nginx -t`, inicialización PostgreSQL, arranque Odoo, emisión/renovación TLS, pruebas de firewall/egreso, usuarios, cookies, API, pagos, reinicios, copias/restauraciones y todos los AC contra Odoo. No se repiten regresiones de El Guiti porque no se ha cambiado código funcional ni arrancado su servidor. Los resultados T22/T23 siguen siendo históricos.

## 11. Estado de autorización

El alcance autorizado ahora es **solo documentación y preparación**, ya realizado. La solicitud anterior para instalar en Windows queda retirada. No se pide contratar, instalar, facilitar credenciales ni abrir puertos en este turno. Un despliegue futuro necesitará elegir proveedor, confirmar precio mensual final y autorizar recursos, configuración y acceso por separado. Sin commit ni push.
