# Plantillas del laboratorio Odoo 19 en VPS

**Solo preparación. No se ha contratado un VPS, instalado nada, solicitado secretos ni ejecutado Docker.** No ejecutar estos archivos en el ordenador de empresa. El plan y los precios están en `../../ODOO_FASE1_PREPARACION.md`. Este directorio no cambia el código funcional de El Guiti.

## Archivos y límites de verificación

- `compose.yaml`: tres servicios con perfil explícito `lab`, volúmenes persistentes, redes internas y un único puerto previsto en el VPS: HTTPS 443. Está escrito en JSON, que también es YAML válido, para poder revisar su estructura con la biblioteca estándar sin instalar herramientas.
- `images.env.example`: referencias de imágenes con digest pendiente; no contiene credenciales. La imagen oficial Odoo ofrece `19.0-20261102`; PostgreSQL publica `17.11-bookworm`. No se han descargado ni comprobado sus digests. Seleccionarlos/registrarlos en el VPS antes de ejecutar. No usar `latest` ni actualizar sin repetir pruebas.
- `init-db.sh`: solo en un volumen PostgreSQL vacío; crea rol `odoo` sin superusuario ni capacidad de crear bases, y la base `guiti_spike_f1` de su propiedad. El administrador PostgreSQL tiene un secreto distinto y nunca se usa desde Odoo.
- `odoo.conf.template`: una base, sin listado/gestor público, `proxy_mode`, cron deshabilitado, sin correo saliente ni datos demo generales. El bind `0.0.0.0:8069` es **dentro del contenedor**, sin puerto de host.
- `launch-odoo.py`: arranque exclusivo del contenedor, genera configuración privada en tmpfs y pasa a Odoo solo la ruta, no la contraseña en argumentos. Admite argumentos de inicialización explícitos. La imagen debe ejecutar este servicio como su usuario `odoo`, nunca como root.
- `nginx.conf`: TLS 1.2/1.3, lista de IP permitidas, rechazo de gestor de bases y sustitución de cabeceras proxy. Host `.invalid` y dirección TEST-NET deliberados: deben sustituirse por un dominio e IP autorizados antes de una futura validación. No es un sitio publicado.
- `check_preparation.py`: revisión local sin red de JSON/estructura, puertos, perfil, redes, secretos, configuración y sintaxis Python. No valida Compose contra su motor, Nginx contra su binario, SQL contra PostgreSQL ni arranque de Odoo.
- `addons-spike/`: reservado; no contiene un módulo de integración implementado.

Fuentes técnicas: [imagen oficial Odoo](https://hub.docker.com/_/odoo), [PostgreSQL](https://hub.docker.com/_/postgres), [secretos Compose](https://docs.docker.com/compose/how-tos/use-secrets/), [Docker Engine en Ubuntu](https://docs.docker.com/engine/install/ubuntu/). Las versiones de imágenes son referencias a comprobar de nuevo antes de desplegar, no un lock ejecutado.

## Acceso futuro y firewall

Diseño para Ubuntu Server 24.04 LTS de 64 bits, x86-64, Docker Engine y plugin Compose v2 mantenidos. No Docker Desktop, Windows ni PostgreSQL en el PC. Panel del proveedor con MFA; SSH en 22 solo desde IP de administración autorizada, por clave, usuario nominal y sudo. Deshabilitar login root remoto y por contraseña después de probar usuario/clave y consola de rescate. No montar el socket Docker en contenedores; acceso al grupo Docker equivale prácticamente a root.

Reglas previstas para **el VPS, no aplicadas**:

| Destino | Quién podría entrar tras autorizar el despliegue |
| --- | --- |
| TCP 22 | IP administrativa concreta; no todo Internet |
| TCP 443 | IP pública de salida de la red de ensayo y administradores |
| TCP 80, 5432, 8069, 8072 y resto | Denegados |
| IPv6 | Mismas restricciones si se usa; si no, no publicar AAAA y bloquear entrada no prevista |

Aplicar el filtro perimetral del proveedor y el filtrado del host, verificando desde una IP no permitida. Las publicaciones Docker pueden eludir reglas UFW: **UFW por sí solo no acredita aislamiento**. Si el proveedor no ofrece filtrado stateful equivalente, preparar la política compatible con el backend iptables/nftables de Docker antes de levantar contenedores; no desactivar las reglas de Docker a ciegas. [Docker: firewall y puertos](https://docs.docker.com/engine/network/packet-filtering-firewalls/).

La lista de IP en Nginx añade defensa, pero debe validarse que ve la IP cliente correcta con la configuración real de Docker. No confiar en cabeceras que el cliente envíe para autorizar acceso. El proxy escribe de nuevo IP, host, protocolo y puerto; Odoo solo comparte su red de aplicación con ese proxy. PostgreSQL no tiene `ports` ni red de borde. Odoo y PostgreSQL están en redes `internal`, sin salida directa a AEAT, SMTP, bancos o IAP. Los cron están deshabilitados; no se ensayará aún procesamiento automático fiscal. Nginx tiene red de borde, pero no se configura como proxy de salida genérico.

## HTTPS y secretos: preparación, sin pedirlos ahora

Usar en el futuro un subdominio de un dominio autorizado y certificado público válido. Como solo se prevé abrir 443 a las IP del ensayo, emitir/renovar mediante **DNS-01**, sin depender de HTTP-01 ni abrir 80. El certificado se importa en `/etc/el-guiti-lab/tls/`, fuera del checkout. Renovación y recarga de Nginx deben probarse; no hay cliente ACME ni automatización DNS instalados por este paquete. Si no existe un dominio autorizado, ese dato queda pendiente; no se pide ni contrata ahora. No usar excepciones TLS ni `verify=False`.

Tres secretos distintos, generados **en el futuro VPS**: `pg_admin_password`, `odoo_db_password`, `odoo_master_password`. Ningún valor real o predeterminado se proporciona aquí. Directorio `/etc/el-guiti-lab/secrets/` fuera del repositorio; archivos de una línea, al menos 32 caracteres aleatorios, permisos mínimos. El secreto de la API del futuro puente y las cuentas web serán distintos también. No pasarlos en CLI, capturas ni ficheros de entorno compartidos.

Compose local monta secretos como archivos; no es una bóveda cifrada ni permite asumir remapeo de UID/GID para archivos bind. Revisar el UID/GID del usuario `odoo` de la imagen fijada y dar lectura solo al grupo adecuado; proteger los directorios padre. PostgreSQL inicializa con su secreto de administración y Nginx master lee su clave TLS con permiso root. Los logs no deben incluir cabeceras ni cuerpos de autenticación. La configuración temporal Odoo queda con permiso 0600, en tmpfs, y no se monta en otros contenedores. La administración del host sigue pudiendo leer memoria/secretos: mantener acceso restringido.

`images.env` solo contendrá imágenes/digests y rutas; guardarlo igualmente fuera del repositorio, por ejemplo `/etc/el-guiti-lab/images.env`. No subir claves privadas, contraseñas, base de datos, filestore, copias o `.env` a Git. Registrar versiones, cambios y recursos del VPS en documentación sin secretos.

## Secuencia futura de instalación y validación — NO ejecutar ahora

1. Tras elegir proveedor y autorizar un presupuesto exacto, crear VPS de prueba en región UE y aplicar la restricción de acceso inicial. Elegir plazo mensual o cobro por uso, sin compromiso anual para un ensayo corto.
2. Preparar SSH/MFA, actualizaciones, Docker/Compose desde repositorios oficiales y política de firewall; registrar su versión. No usar este ordenador de empresa como host de Docker ni colocar software Odoo/PostgreSQL en él.
3. Copiar solo este directorio, sustituir el hostname y CIDR ficticios, emitir/importar TLS por DNS-01 y generar los secretos externos. Inspeccionar las imágenes oficiales y registrar cada referencia `tag@sha256:...` para x86-64 en el archivo externo. No copiar ninguna base/copia real de El Guiti.
4. Ejecutar en el VPS `docker compose --env-file /etc/el-guiti-lab/images.env --profile lab config --quiet`. Verificar `nginx -t` dentro de una ejecución aislada del servicio y permisos de TLS. Son comprobaciones pendientes; un parser JSON local no las sustituye.
5. Iniciar solo `db`. Inicializar Odoo sin HTTP mediante una ejecución única del servicio, con `--init=base,point_of_sale,pos_restaurant,l10n_es --without-demo=all --stop-after-init --no-http`. El rol de aplicación es propietario de la base ya creada. Crear cuentas y configurar empresa exclusivamente ficticias mediante un paso administrativo aislado; nunca habilitar el gestor de bases por Internet para el bootstrap.
6. Arrancar Odoo y HTTPS; comprobar `/web/login`, TLS, sesión, proxy y acceso denegado desde fuera de la lista. Mientras Odoo arranca, el proxy puede devolver 502: no se considera un arranque correcto hasta comprobar acceso y base. La salud PostgreSQL usa TCP, para no dar por listo su servidor Unix temporal de inicialización.
7. Verificar rol `odoo` sin superusuario/CREATEDB, IP y esquema externos, cookies Secure/HttpOnly/SameSite, bloqueo del gestor y aislamiento de 5432/8069/8072. Si no se obtiene cookie segura, detener el ensayo y corregir el proxy; no rebajar TLS.
8. Instalar/probar los módulos VeriFactu en copia de la base, manteniendo cron y salida externa bloqueados. Registrar instalación/errores; no activar envíos fiscales ni utilizar NIF/certificados reales.
9. Ejecutar el escenario de 12,50 € y las variantes descritas en el plan; después el adaptador separado con tráfico solo saliente desde un equipo autorizado. No se ha implementado ese adaptador aquí.
10. Probar parada/reinicio, recuperación y restauración en otro volumen/conjunto de servicios antes de declarar reproducibilidad. Archivar resultados PASA/FALLA/NO EJECUTADO, consumo, latencia y coste real.

No hay script de contratación, cloud-init, Terraform ni automatismo que cree recursos o abra puertos. Estos pasos son un guion de revisión, no acciones autorizadas por la preparación.

## Copia, parada y eliminación futura

Guardar PostgreSQL **junto con** el filestore Odoo y la configuración/versiones; una copia SQLite de T23 no respalda Odoo. Para una instantánea coordinada del laboratorio, parar el puente y Odoo, mantener PostgreSQL activo durante `pg_dump` y copiar el volumen del filestore sin escritores; incluir manifiesto con hora, imagen/digest y hash. Exportar cifrado a un destino independiente autorizado. Ensayar restauración en base/volúmenes nuevos y comparar pedidos, pagos y adjuntos. El snapshot del proveedor es adicional, no prueba de consistencia de la aplicación. No hay tarea de backup ni almacenamiento externo contratados ahora.

Una pausa de servicios con `docker compose stop` conserva volúmenes. Apagar el VPS también conserva recursos, y **no equivale a darlo de baja**. Para terminar:

1. Cerrar el ensayo y exportar únicamente la evidencia y copia ficticias que se quieran conservar; verificar su lectura antes de eliminar.
2. Parar puente y contenedores. `docker compose down` conserva volúmenes; solo tras confirmar que son los del laboratorio y que se acepta su pérdida, eliminarlos explícitamente (o `down --volumes`). No ejecutar `docker system prune --volumes` sobre un host con otros proyectos.
3. En DigitalOcean, **Destroy Droplet** y revisar por separado snapshots, backups, volúmenes e IP reservada: pueden tener vida/coste propios. Apagar no detiene su facturación. [Tarificación](https://docs.digitalocean.com/products/droplets/details/pricing/) y [borrado](https://docs.digitalocean.com/products/droplets/how-to/destroy/).
4. En OVHcloud, tramitar la **baja del servicio** en el panel y confirmar fecha efectiva/fin de renovación; revisar el compromiso elegido y los extras. No asumir devolución proporcional ni baja por apagar o borrar una VM dentro del sistema. [Guía oficial de baja](https://docs.ovhcloud.com/es/guides/account-and-service-management/managing-billing-payments-and-services/how-to-cancel-services).
5. Eliminar discos/copias/IP u otros extras del proyecto que no se retengan; quitar DNS/AAAA y revocar tokens/usuarios técnicos y acceso SSH del ensayo. Revisar facturación y fecha de baja en el proveedor. No cancelar dominios o recursos ajenos reutilizados.

Nada se ha detenido o eliminado en proveedores: no se ha contratado ninguno.
