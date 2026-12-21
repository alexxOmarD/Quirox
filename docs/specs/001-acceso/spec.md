# Spec 001 · Acceso, roles y aislamiento por consultorio

- Status: draft · Owner: Alexis · PROJECT principles: 1, 2, 4, 6, 7
- Fuente: `IDEA.md` §2, §4, §6, §9 y §10. El anexo `Quirox_idea_v4.md` (permisos y reglas) no está en el repo: lo que dependería de él está marcado **[propuesta, no verificado]**.
- Compañeros: `plan.md` (diseño y STRIDE), `permisos.md` (matriz), ADR 0002 y 0003.

## Problem
El cirujano, desde el celular, y su asistente, desde la computadora, trabajan sobre la misma ficha del paciente (`IDEA.md` §1 y §2). La ficha contiene datos de salud, que la LFPDPPP 2025 considera sensibles (§10). Cada persona necesita entrar con su propia identidad y su propio rol, el paciente debe poder entregar documentos sin crear una cuenta, y ningún consultorio puede ver datos de otro.

## Stories
- Como médico, quiero entrar con mi correo y contraseña desde el celular, para capturar sin compartir mi cuenta.
- Como asistente, quiero mi propia cuenta, para agendar y cobrar con mis permisos y que quede quién hizo qué.
- Como médico, quiero invitar a mi asistente, para darle acceso sin conocer su contraseña.
- Como paciente, quiero subir mis documentos con una liga, sin crear una cuenta.
- Como médico, quiero que los datos de mi consultorio no los vea nadie de otro.

## Acceptance criteria (EARS)
Cada criterio termina con el nombre del test en que se convierte y la tarea que lo implementa. Los nombres marcados con `*` ya están en `.uak/TASKS.md`; los demás los propone esta spec.
Los valores entre llaves están en la tabla «Parámetros» y son **[propuesta, no verificado]**.

### Login
- A1. When un usuario activo envía su correo y contraseña correctos, the system shall crear una sesión y entregarla solo en una cookie `HttpOnly`, `Secure`, `SameSite=Lax`. · `login_correcto_crea_sesion`* (QRX-009)
- A2. If la contraseña es incorrecta, the system shall responder 401 sin crear sesión. · `login_con_contrasena_incorrecta_no_crea_sesion`* (QRX-009)
- A3. If el correo no existe o el usuario está desactivado, the system shall responder con el mismo código, cuerpo y trabajo de hash que A2. · `login_no_revela_si_el_correo_existe` (QRX-009)
- A4. If se acumulan {intentos} fallos para el mismo correo desde la misma IP dentro de {ventana}, the system shall responder 429 con `Retry-After` durante {bloqueo}, aunque la contraseña sea correcta. · `demasiados_intentos_bloquean_temporalmente`* (QRX-009)
- A6. If una misma IP supera {techo IP} intentos en {ventana} entre todos los correos, al entrar o al aceptar una invitación, the system shall responder 429 antes de calcular el hash. La IP se toma solo del salto del proxy de confianza configurado. · `limite_por_ip_frena_el_rociado_de_contrasenas` (QRX-009)
- A7. When una cuenta supera el techo por cuenta, the system shall demorar {demora} cada respuesta de login de esa cuenta, sin bloquearla. · `techo_por_cuenta_demora_sin_bloquear` (QRX-009)
- A5. The system shall guardar las contraseñas solo como hash argon2id. · `contrasena_se_guarda_como_hash` (QRX-009)
- A8. While un correo esté bloqueado desde una IP (A4), the system shall seguir aceptando su login correcto desde otra IP. · `bloqueo_de_una_ip_no_bloquea_otra` (QRX-009)
- A9. If la contraseña nueva, al aceptar una invitación o al cambiarla, tiene menos de {contraseña mínima}, the system shall responder 422 sin guardarla. · `contrasena_corta_se_rechaza` (QRX-009)

### Sesión
- S1. While la petición no tenga una sesión vigente, the system shall responder 401 en todo endpoint que no sea público (lista en `plan.md`). · `sin_sesion_responde_401` (QRX-009)
- S2. When el usuario cierra sesión, the system shall invalidarla en el servidor, de modo que la misma cookie deje de servir. · `logout_invalida_la_sesion` (QRX-009)
- S3. If una sesión supera {inactividad} sin uso o {vida máxima} desde su creación, the system shall rechazarla. · `sesion_expirada_se_rechaza` (QRX-009)
- S4. When un usuario cambia su contraseña o es desactivado, the system shall invalidar sus sesiones (al cambiar contraseña, todas menos la actual). · `desactivar_usuario_cierra_sus_sesiones`, `cambiar_contrasena_cierra_las_demas_sesiones` (QRX-009)
- S6. If al cambiar la contraseña la actual es incorrecta, the system shall responder 403 sin cambiarla. · `cambiar_contrasena_exige_la_actual` (QRX-009)
- S5. If una petición que escribe autenticada por cookie, el login o la aceptación de una invitación no trae un `Origin` igual al de la aplicación, the system shall responder 403 sin efectos. · `escritura_de_otro_origen_se_rechaza` (QRX-009)

### Roles
- R1. The system shall asignar a cada usuario exactamente un rol, `medico` o `asistente`, y un solo consultorio **[propuesta: un solo consultorio]**. · `usuario_tiene_un_rol_y_un_consultorio` (QRX-009)
- R2. If un asistente intenta firmar una nota clínica, the system shall responder 403 y dejar la nota sin firmar. · `asistente_no_puede_firmar_notas`* (QRX-009)
- R3. If un rol no tiene permiso según `permisos.md`, the system shall responder 403, sin importar lo que muestre la pantalla. · `permisos_por_rol_siguen_la_matriz` (QRX-009)
- R4. The system shall tomar el usuario y el consultorio de la sesión en el servidor, leer su rol vigente de `usuarios` en cada petición e ignorar los que envíe el cliente. · `rol_y_consultorio_no_se_toman_del_cliente` (QRX-009)

- R7. The system shall exigir que todo endpoint que no esté en la lista pública declare recurso y acción. · `todo_endpoint_declara_permiso` (QRX-009)
- R5. If un médico intenta firmar la nota de otro médico, the system shall responder 403. · `solo_el_autor_firma_su_nota` (QRX-009)
- R6. If un médico intenta desactivarse, quitarse el rol o dejar al consultorio sin médico activo, the system shall rechazarlo. · `no_se_puede_quitar_el_ultimo_medico` (QRX-009)

### Invitación de usuarios
- I1. When un médico invita un correo con un rol, the system shall crear una liga de un solo uso con vencimiento {vida invitación}. · `medico_invita_usuario` (QRX-009)
- I2. If quien invita es asistente, the system shall responder 403. **[propuesta, no verificado: solo el médico invita]** · `asistente_no_puede_invitar` (QRX-009)
- I3. When el invitado acepta una liga vigente y define su contraseña, the system shall crear el usuario en el consultorio de quien invitó, con el rol de la invitación. · `aceptar_invitacion_crea_usuario_en_el_consultorio` (QRX-009)
- I4. If la liga de invitación está vencida, usada, revocada o no existe, the system shall rechazarla con la misma respuesta. · `invitacion_vencida_o_usada_se_rechaza` (QRX-009)
- I5. If el correo invitado ya pertenece a un usuario, the system shall no crear una segunda cuenta ni cambiar su consultorio. · `invitacion_no_mueve_usuarios_entre_consultorios` (QRX-009)
- I6. When un médico desactiva un usuario de su consultorio, the system shall impedirle entrar, conservar sus registros y revocar las invitaciones pendientes que creó. · `usuario_desactivado_no_entra_y_conserva_registros`, `desactivar_revoca_sus_invitaciones` (QRX-009)
- I7. When se acepta una invitación, the system shall consumirla de forma atómica y exigir que quien la creó siga activo. · `invitacion_solo_se_usa_una_vez` (QRX-009)
- I8. The system shall responder igual al invitar, exista o no el correo en otro consultorio; aceptar una invitación de un correo ya registrado responde como I4. · `invitar_no_revela_correos_de_otro_consultorio` (QRX-009)

### Acceso del paciente por liga con token
- L1. When un médico o asistente genera una liga de documentos, the system shall ligarla a un solo paciente y un solo consultorio, con vencimiento {vida liga}, y permitir revocarla. · `liga_queda_ligada_a_un_paciente` (QRX-019)
- L2. While la liga esté vigente, the system shall permitir solo subir documentos y leer lo que dice L7; no permite leer, listar ni descargar datos del expediente. · `liga_no_permite_leer_el_expediente` (QRX-019)
- L3. If la liga está vencida, the system shall rechazar la subida. · `liga_vencida_rechaza_la_subida`* (QRX-019)
- L4. If se usa una liga para otro paciente o consultorio, the system shall rechazarla sin revelar que ese paciente existe. · `liga_de_un_paciente_no_sube_a_otro`* (QRX-019)
- L5. If la liga está revocada o no existe, the system shall responder igual que una vencida. · `liga_revocada_rechaza_la_subida` (QRX-019)

- L6. The system shall no escribir el token de una liga en los logs de la aplicación ni de acceso. · `token_de_liga_no_aparece_en_logs` (QRX-019)
- L7. When se consulta `GET /api/ligas/{token}` con una liga vigente, the system shall devolver solo el aviso de privacidad, sus finalidades y los tipos permitidos, nada del paciente; si no está vigente, responde 410. · `liga_abierta_no_expone_datos_del_paciente` (QRX-019)

Los tipos, tamaños y estados de los archivos, y el aviso y consentimiento, son de la spec 002.

### Aislamiento por consultorio
- C1. If un usuario pide o modifica por id un registro de otro consultorio, the system shall responder 404 sin cambiar nada. · `usuario_no_ve_pacientes_de_otro_consultorio`* (QRX-009)
- C5. If una escritura referencia un registro de otro consultorio, the system shall rechazarla sin crear ni cambiar nada. · `referencia_a_otro_consultorio_se_rechaza` (QRX-009)
- C2. While la aplicación esté conectada a la base con el consultorio A, the system shall devolver cero filas de otros consultorios aunque la consulta no filtre. · `rls_oculta_filas_sin_filtro_en_el_servicio` (QRX-009)
- C3. If no se ha fijado el consultorio en la transacción, the system shall devolver cero filas y rechazar escrituras. · `sin_consultorio_fijado_no_hay_filas` (QRX-009)
- C4. If el rol de base de datos de la aplicación es superusuario, tiene `BYPASSRLS`, es dueño de las tablas, es miembro de `quirox_auth` o `quirox_owner`, o puede crear objetos en `public`, the system shall declararse no listo (`/api/ready` 503). · `ready_falla_si_el_rol_de_la_base_evade_rls` (QRX-009)

### Verificación en dos pasos (P1 en el backlog; requisito antes del primer dato real)
- T1. While un médico no haya activado TOTP, the system shall permitirle solo activarlo, una vez que QRX-030 esté desplegado. · `medico_sin_2fa_solo_puede_activarlo` (QRX-030)
- T2. When la contraseña es correcta y el usuario tiene TOTP, the system shall no crear la sesión hasta recibir un código válido. · `codigo_totp_valido_completa_el_login`*, `codigo_invalido_no_completa_el_login`* (QRX-030)
- T4. While falta el segundo paso, the system shall guardar solo un boleto pendiente en el servidor, válido {vida boleto} y {intentos TOTP} intentos; después pide la contraseña otra vez. · `boleto_2fa_vence_y_limita_intentos` (QRX-030)
- T5. If se repite un código TOTP ya aceptado, the system shall rechazarlo. · `codigo_totp_no_se_reutiliza` (QRX-030)
- T3. When se usa un código de respaldo, the system shall no aceptarlo otra vez. · `codigo_de_respaldo_solo_sirve_una_vez`* (QRX-030)

## Parámetros [propuesta, no verificado]
Ninguno sale de `IDEA.md`. Se configuran por entorno.

| Parámetro | Propuesta |
|---|---|
| {intentos} / {ventana} / {bloqueo} | 5 / 15 min / 15 min |
| Techo por cuenta, cualquier IP (solo demora) | 20 fallos por hora |
| {demora} | 5 s |
| {techo IP} | 30 intentos / 15 min |
| {vida boleto} / {intentos TOTP} | 5 min / 5 |
| {inactividad} / {vida máxima} de sesión | 12 h / 7 días |
| {vida invitación} | 72 h |
| {vida liga} | 72 h |
| {contraseña mínima} | 12 caracteres |

## Non-functional
- Privacidad: ningún correo, nombre, contraseña, token ni cookie en logs; solo ids. Ningún dato real en desarrollo ni pruebas (`IDEA.md` §9).
- Latencia: la validación de sesión es una sola consulta indexada y no rompe el p95 de 300 ms propuesto en `PROJECT.md`. El login queda fuera de esa meta porque argon2id es lento a propósito.
- Accesibilidad: login e invitación cumplen WCAG 2.2 AA a 390 px y en escritorio, en español (México).
- Legal: según `IDEA.md`, los datos de salud son sensibles (LFPDPPP 2025) y el formulario web necesita consentimiento y aviso de privacidad (es de la tarea de solicitudes). Las notas firmadas solo reciben adendas (NOM-004). Esta spec no afirma otros requisitos legales.

## Out of scope
- Registro público de consultorios: el primer médico se crea con un comando del operador **[propuesta]**.
- Recuperación de contraseña por correo, inicio de sesión social, varias sedes con permisos distintos, rol de administrador.
- Cuentas de paciente.
- Contenido y límites de los archivos subidos (spec 002).
- Bitácora (QRX-011): esta spec solo dice qué eventos de acceso se le entregan (`plan.md`).

## Open questions
- [ ] ¿Se puede agregar `Quirox_idea_v4.md`? Ahí están los permisos reales y puede cambiar `permisos.md`. · responde Alexis
- [ ] ¿Un médico puede pertenecer a más de un consultorio? Aquí: no. · responde el cliente
- [ ] ¿`sede` es un lugar dentro de un consultorio (no un límite de aislamiento)? Aquí: sí. · responde el cliente
- [ ] ¿La asistente puede leer las notas clínicas? Aquí: sí, porque prepara el informe médico. · responde el médico piloto
- [ ] ¿Solo el médico invita y desactiva usuarios? · responde el médico piloto
- [ ] ¿Qué pasa si alguien olvida su contraseña? Aquí: el operador la restablece con un comando. · responde Alexis
- [ ] ¿El formulario de solicitud es una página de Quirox enlazada desde la web del doctor (mismo origen) o va incrustado en su dominio (CORS solo para ese origen)? · responde el cliente
- [ ] ¿Se aceptan los parámetros propuestos? · responde Alexis
