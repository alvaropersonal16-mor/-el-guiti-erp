# Continuar tras T20

Cambio posterior autorizado: modo visual local sin login mediante `.\.venv\Scripts\python.exe .\run_demo.py --demo-local --port 8876`. Está desactivado por defecto, usa datos temporales y actor DEMO; el arranque sin argumento conserva login. Ver INSTALACION.md y PRUEBAS_DEMO_LOCAL.md. Regresión 70 tests OK y flujo completo en navegador local comprobado, sin validación de dispositivos físicos ni avance de T21–T26.

T00-T20 completados en desarrollo. Detenido al finalizar T20 por la ultima peticion del usuario. No implementar T21 ni posteriores sin nueva peticion.

Flask 3.1.3 y Waitress 3.0.2 ya estaban disponibles y se usaron sin descargar. Requirements fijados y licencias incluidas. Esquema SQLite actual: v7, con copia previa y rollback de migracion. Transporte Flask/Waitress, identidad/permisos, auditoria/recibos, deshacer con version/ventana y anulaciones autorizadas implementados.

Leer PLAN.md, REGLAS.md, PRUEBAS_T16_T20.md, INFORME_T16_T20.md e INSTALACION.md. INFORME_2026-11-03.md es registro historico del bloqueo anterior, ya resuelto.

Bateria final: 66 tests OK (46,954 s), tests/resultado_final_t20.log. Validacion -O: 3 tests OK (2,838 s), tests/resultado_t20_optimizado.log. Node: client_t16_t20.js PASS con DOM/red simulados, no navegador fisico. No se declara PASS Playwright: revision automatica fallo por capacidad para la ejecucion de codigo y navegacion quedo sin resultado.

No hay aprobacion de produccion, conexion con Agora ni datos reales. No se hizo commit ni push. Faltan carta real, pantallas/Wi-Fi reales, backup/restauracion operativos, despliegue y piloto supervisado (T21-T26). PREPARACION_T21_T26.md detalla los requisitos externos.

Para repetir pruebas: .\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
Para demo temporal: .\.venv\Scripts\python.exe .\run_demo.py
No ejecutar server.py directamente para pruebas.
