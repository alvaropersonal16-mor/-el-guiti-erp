# Preparación de publicación privada en GitHub

Fecha: 3 de noviembre de 2026. **Informe de preparación previo al primer commit/push.** El usuario ha autorizado expresamente crear el repositorio privado, hacer el commit inicial y publicar main. Los resultados de revisión y pruebas siguientes corresponden al contenido preparado antes de esa publicación.

## Destino y punto de autorización

- Nombre confirmado por el usuario: **el.guiti.pda**.
- Visibilidad prevista: **privado**.
- Propietario confirmado por el usuario: **alvaropersonal16-mor**, perfil https://github.com/alvaropersonal16-mor.
- URL de destino verificada: **https://github.com/alvaropersonal16-mor/el.guiti.pda**; la API de GitHub confirma propietario/nombre y visibilidad privada.
- Rama local: **main**.
- Remoto configurado: **origin**, https://github.com/alvaropersonal16-mor/el.guiti.pda.git, para fetch y push. `ls-remote` confirma que está vacío antes del primer push.
- Se ha comprobado la cuenta autenticada mediante Git Credential Manager y la API de GitHub, sin mostrar credenciales. No ha sido necesario instalar GitHub CLI ni conectar el plugin.
- El usuario ha aprobado explícitamente el destino, main y los 78 archivos del inventario, incluyendo el commit inicial y primer push. Dar solo el nombre de cuenta no se trató como autorización: se esperó su respuesta afirmativa posterior.

El destino se ha preparado como repositorio **privado vacío**, sin README, licencia ni .gitignore generados por GitHub. No se incluyen tokens en origin. Este informe se incorpora al commit inicial; la comprobación final del hash remoto se realiza después del push y se comunica al usuario.

## Situación inicial e historial

La carpeta no era un repositorio Git y no pertenecía a un repositorio padre. No había rama, remotos, índice ni commits anteriores que auditar. Se ha inicializado Git localmente con rama main. `git rev-list --all --count` devuelve 0; no hay referencias ni reflogs anteriores; `git fsck --full --no-reflogs` no encontró objetos históricos recuperables y avisa de la ausencia normal de referencias en el repositorio nuevo.

El entorno de ejecución tiene un usuario Windows distinto del propietario de la carpeta. Git detectó «dubious ownership»; las comprobaciones se ejecutan con `-c safe.directory=C:/Users/Usuario/Desktop/el_guiti_prototipo` **solo en cada comando**, sin cambiar la configuración global ni usar un comodín. Esta excepción no es necesaria por defecto al clonar en una carpeta propiedad de tu usuario en casa.

Los archivos candidatos están enumerados exactamente en **PUBLICACION_ARCHIVOS.txt**. Se conserva el código actual, incluidas carta, barra, PDA y notas, sin revertir cambios previos de otras sesiones. En este trabajo solo se ajustan .gitignore y documentación de publicación/instalación. El índice Git permite revisar el diff inicial completo sin crear un commit.

## Exclusiones y revisión de contenido

`.gitignore` excluye bases SQLite y diarios, copias/volcados, .env, archivos de accesos, claves/certificados privados, entornos virtuales, dependencias instaladas, cachés, logs, capturas, instaladores/archivos comprimidos e instalaciones Odoo/PostgreSQL. También excluye configuraciones locales y directorios de herramientas/credenciales del usuario. **No elimina ningún archivo local.**

Se comprobó con `git check-ignore --no-index` que quedan fuera .venv, .playwright-mcp, tests/capturas, logs de tests/spike, guiti.db, SQLite anidado, .env anidado, accesos-demo.json, credentials.json, claves PEM, odoo/ y PostgreSQL/. Algunas rutas son ejemplos de comprobación de reglas, no archivos creados. Ningún candidato tiene cabecera de base SQLite, formato binario o enlace simbólico.

La revisión por patrones cubre claves privadas, tokens GitHub, claves AWS, JWT, claves API con prefijos conocidos, URLs con credenciales y asignaciones literales de contraseña/token. No encontró secretos reales. Las únicas asignaciones largas de contraseña identificadas corresponden a fixtures explícitos en tests/auth_helper.py y tests/test_security.py: crean usuarios en bases temporales. Se conserva ese código de pruebas; **no son accesos a una instalación real**, y README advierte que no deben reutilizarse. Las credenciales aleatorias de las demos viven fuera del proyecto y no forman parte del índice.

Los planes y documentos se conservan por petición del usuario, incluido el catálogo y los análisis de TPV. Contienen contexto del proyecto/restaurante y fuentes públicas, no exportaciones de comandas, cuentas o usuarios operativos. BENCHMARK_T15.json es una medición sintética, no una base de pedidos. Los informes históricos pueden mencionar rutas locales y evidencias que se quedan fuera de Git: se conserva su resultado escrito, no los logs/capturas.

spike_tpv01 solo publica **p2_model.py y test_p2.py**. Son un modelo desechable y pruebas con TemporaryDirectory, datos ficticios y OdooStub local; no contienen una instalación Odoo, PostgreSQL ni integración de red. El parámetro real_mode del modelo es una comprobación de reglas fiscales del experimento, **no una conexión real**.

La revisión es local y por patrones más inspección de los puntos de credenciales/conexión; no sustituye una herramienta externa de detección de secretos ni garantiza reconocer todo formato arbitrario de secreto. No existía historial previo que pudiera contenerlos.

## Pruebas ejecutadas antes de preparar el push

Todas con datos temporales; sin Ágora, Odoo real o sistemas del restaurante. No se han modificado funciones de la aplicación para conseguir estos resultados.

| Comando desde la raíz | Resultado | Registro local excluido de Git |
| --- | --- | --- |
| `.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v` | **80 tests OK**, 57,742 s | tests/resultado_preparacion_github.log |
| `.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s spike_tpv01 -p test_p2.py -v` | **29 tests OK**, 8,135 s | spike_tpv01/resultado_preparacion_github.log |
| `.\.venv\Scripts\python.exe -O -W error::ResourceWarning -m unittest discover -s tests -p test_validation.py -v` | **3 tests OK**, 2,650 s; repetición optimizada | tests/resultado_optimizado_preparacion_github.log |
| `node tests/client_t16_t20.js` | PASS, DOM/red simulados | Salida revisada en esta sesión |
| `node tests/client_pda_cart.js` | PASS, DOM/red simulados | Salida revisada en esta sesión |
| `node tests/run_browser.js` | **10/10 PASS**, Chromium 140.0.7339.16 | tests/resultado_navegador_preparacion_github.log |
| `.\.venv\Scripts\python.exe -m pip check` | Sin dependencias rotas | Salida revisada en esta sesión |

Entorno: Windows, Git 2.55.0.windows.5, Python 3.13.0, SQLite 3.45.3, Node 24.21.0. Playwright local disponible en la caché de herramientas: 1.64.0-alpha-1790635538000; no se incluye ni instala en el repositorio. Las dependencias Python se fijan en requirements.txt. Playwright es opcional y sin lockfile: debe comprobarse su reproducción en el PC de casa. No se ha ejecutado una instalación limpia en otro Windows ni pruebas en PDA/Wi-Fi/impresoras físicos.

## Revisión que se presenta antes de publicar

Revisar `git diff --cached --stat`, `git diff --cached`, `git status --short` y PUBLICACION_ARCHIVOS.txt. Al ser un repositorio nuevo, todo el contenido aparece como añadido: eso no significa que se haya reescrito la aplicación durante esta tarea. Los logs y capturas históricos permanecen locales e ignorados.

Con destino, privacidad y autorización ya comprobados, se ejecuta el commit inicial y primer push de main, sin force. Si cambia cualquier archivo antes de publicar, repetir el inventario y la revisión de secretos/diff para esa nueva versión. La conexión de GitHub por sí sola no se consideró autorización.

Revisión final del índice anterior al commit: **78 archivos**, coincidentes con PUBLICACION_ARCHIVOS.txt; ninguno ignorado añadido, ningún binario/SQLite ni patrón de secreto detectado en los blobs preparados. `git diff --cached --check` OK; sin diferencias locales respecto del índice. El repositorio inicial no tenía commits; origin se configuró solo después de verificar el destino autorizado. Los avisos LF/CRLF de Git corresponden a normalización de finales de línea en Windows, no a cambios de lógica. Se han comprobado las salidas 0 de las baterías principal, spike, optimizada y de navegador.

## Segunda publicación: repositorio privado el-guiti-erp (6 de noviembre de 2026)

- Destino solicitado: **alvaropersonal16-mor/el-guiti-erp**, privado. Al preparar no existía (GitHub responde «not found» con las credenciales de la cuenta); debe crearse vacío y privado antes del push.
- El repositorio anterior **el.guiti.pda** (remoto `origin`, commit `afee98a`) es privado: la API anónima responde 404 y `git ls-remote` autenticado responde.
- Historial revisado completo (`git log -p --all`): solo contraseñas ficticias de pruebas (`test-only-password-12345`) y el correo del autor de los commits. Sin claves, tokens ni bases.
- Archivos nuevos y modificados revisados por patrones de secretos, correos e IP: solo credenciales ficticias de tests, referencias a ficheros de secretos externos (`/run/secrets/...`) en `infra/` e IP de documentación (198.51.100.10).
- `.gitignore` ampliado (Flask, SQLite, VS Code, Windows) y con excepción `!.env.example`. `.env.example` sin credenciales: la aplicación no usa variables de entorno.
- Inventario exacto del commit: `PUBLICACION_ARCHIVOS.txt`. El push solo se hace con autorización expresa del usuario.
