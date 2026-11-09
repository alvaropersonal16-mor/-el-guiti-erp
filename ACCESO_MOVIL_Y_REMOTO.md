# ERP en el móvil y acceso remoto

## 1. Dentro del bar (red local) — implementado

El ERP (`/erp`) es responsive (probado a 390 px sin desplazamiento horizontal): Para llevar, Reservas, Clientes, Mensajes/cola de impresión e IVA/precios, con el resto de pantallas.

Arrancar la prueba desde un móvil (solo con datos ficticios, base temporal):

```powershell
.\.venv\Scripts\python.exe -B .\run_erp_demo.py --lan --port 8876
```

- Escucha en la red local, **exige inicio de sesión** (usuarios temporales con contraseña aleatoria, en `accesos-lan.json` dentro de la carpeta temporal) y **no** admite el acceso DEMO sin login.
- Solo acepta clientes de redes privadas autorizadas (`--lan-network`, por defecto 192.168/16, 10/8, 172.16/12) y un `Host` que sea una IP privada autorizada o un nombre listado; rechaza proxys (`Forwarded`/`X-Forwarded-*`), peticiones `cross-site` y orígenes ajenos (anti *DNS rebinding* / CSRF). Redes públicas se rechazan al arrancar.
- Abrir desde el móvil: `http://<IP-DEL-PC>:8876/erp` (la IP con `ipconfig`). Firewall de Windows: permitir ese puerto **solo en red privada**.
- Sesión: cookie `HttpOnly`, `SameSite=Strict`, 8 h, CSRF en cada escritura, límite de intentos de login, permisos por rol, auditoría y acciones idempotentes (como en el resto).

**Limitación conocida**: por HTTP plano en la Wi-Fi la cookie no puede llevar `Secure`. Riesgo: alguien dentro de la Wi-Fi podría espiar la sesión. Mitigación: Wi-Fi del personal separada de la de clientes (WPA2/3 con clave robusta, aislamiento de clientes). Antes de uso real conviene HTTPS local (certificado propio instalado en los móviles) o un proxy inverso con TLS.

## 2. Fuera del bar — solo diseño (no implementado)

Principio: **el TPV/servidor nunca se publica en Internet** (ni *port-forwarding*, ni DDNS, ni túnel público al puerto del TPV).

Opción recomendada: **VPN WireGuard** (o Tailscale/ZeroTier en modo privado):

1. El TPV Windows (o el router) actúa de nodo VPN; cada móvil autorizado tiene su clave/dispositivo, revocable individualmente.
2. Con la VPN activa, el móvil entra como si estuviera en la LAN: `http://<IP-VPN-DEL-TPV>:8876/erp`, añadiendo esa red (p. ej. `10.8.0.0/24`) con `--lan-network`.
3. Sin VPN no hay ruta al servidor: no hay nada que atacar desde Internet.
4. Refuerzos: usuario/contraseña de ERP distintos por persona, rol limitado (reservas/agenda sin cobros), MFA del proveedor VPN, registro de conexiones, caducidad de sesión de 8 h.
5. Alternativa descartada por ahora: publicar el ERP detrás de un proxy inverso con TLS y autenticación en la nube. Aumenta la superficie y obliga a sacar datos personales del local.

Pendiente de decidir: proveedor VPN, quién administra las claves, política de baja de dispositivos y HTTPS interno.
