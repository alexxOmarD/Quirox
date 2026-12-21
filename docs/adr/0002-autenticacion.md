# ADR 0002 · Sesión opaca en el servidor, en cookie

- Status: proposed · Date: 2026-12-20 · Decider: Alexis

## Context
Aplicación web y PWA en el mismo origen que la API, con datos de salud. Hay que poder cortar el acceso de inmediato (celular perdido, asistente que deja el consultorio). Son pocos usuarios por consultorio y ya hay PostgreSQL.

## Decision
- Al iniciar sesión se genera un token aleatorio de 256 bits. En la tabla `sesiones` se guarda **solo su SHA-256**.
- Cookie `__Host-quirox_sesion` con `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`, sin `Domain`. Token nuevo en cada login.
- Expiración por inactividad y vida máxima (valores propuestos en la spec 001). Logout, cambio de contraseña y desactivación revocan en la base.
- El token nunca va en el cuerpo de la respuesta, en `localStorage` ni en la URL.
- CSRF: además de `SameSite=Lax`, toda escritura autenticada por cookie, el login y la aceptación de invitación exigen un `Origin` igual al configurado. El formulario público y la subida por liga no usan cookie y se protegen con límites propios. Ningún `GET` cambia estado. El WebSocket hace la misma comprobación.
- Contraseñas con **argon2id** (`argon2-cffi`, parámetros por defecto de la librería, rehash al entrar si cambian). La dependencia requiere `uak decision` y la agrega el dueño de `pyproject.toml` (QRX-001).

## Alternatives
- **JWT sin estado:** no se puede revocar sin una lista en la base, con lo que se pierde su única ventaja.
- **`SameSite=Strict`:** abrir la app desde una liga o aviso llegaría sin sesión.
- **Proveedor de identidad externo:** costo y un tercero con datos de usuarios; no hay decisión ni presupuesto.
- **bcrypt:** válido, pero trunca o limita la contraseña a 72 bytes; argon2id además cuesta memoria.

## Consequences
Cada petición hace una consulta indexada. Revocar es un `UPDATE`. En pruebas hay que usar `https://` en el cliente y mandar `Origin`; en desarrollo sobre `http://localhost` el soporte de cookies `Secure` depende del navegador (no verificado). Revertir a otro esquema cierra todas las sesiones, sin migrar datos de usuarios.
