# Comandos del operador · Quirox

Se corren en una terminal, en la raíz del proyecto y con las variables del entorno donde está la base. Preguntan todo; la contraseña no se ve al escribirla y no se puede pasar como argumento.

## Crear un consultorio y su primer médico
```bash
uv run python -m app.operador alta
```
- Usa la cuenta dueña (`DATABASE_URL`). Antes hay que migrar: `uv run alembic upgrade head`.
- Pide nombre del consultorio, identificador para su página (`dra-lopez`), nombre y correo del médico, cédula e institución del título, y la contraseña dos veces (mínimo 12 caracteres). Cédula e institución pueden quedar pendientes.
- Lo ideal es que el médico escriba su propia contraseña. Si no está presente, dásela por un medio seguro y pídele que la cambie al entrar.

## Restablecer una contraseña olvidada
```bash
uv run python -m app.operador contrasena
```
- Usa la cuenta de la aplicación (`APP_DATABASE_URL`; ver «Cuentas de la base» en `runbook.md`).
- **Antes, confirma que quien lo pide es esa persona**, por ejemplo llamándole al número que ya tenías. El comando no lo comprueba.
- Muestra el nombre y rol de la cuenta antes de pedir la contraseña. Al terminar, cierra todas sus sesiones.
- Si la cuenta tuvo muchos intentos fallidos, el bloqueo sigue hasta 15 minutos. Si está desactivada, sigue sin poder entrar.

## Si algo falla
| Mensaje | Qué hacer |
|---|---|
| `No se cambió nada: …` | Corregir lo que dice y volver a correrlo |
| `Interrumpido: pudo haberse guardado…` | Con `alta`: intentar entrar con ese correo; si ya se creó, repetirlo solo dirá que está en uso. Con `contrasena`: volver a correrlo, no hace daño |
| `Argumentos no válidos…` | Correrlo solo con `alta` o `contrasena`. Si escribiste ahí una contraseña, ya quedó en el historial: usa otra |
| `la URL de la base está mal escrita…` | Corregir la variable que nombra el error; los símbolos de la contraseña van codificados |
| `Falló la base de datos (OperationalError)` | Revisar que la base esté arriba y la URL sea correcta |
| `Falló la base de datos (ProgrammingError)` | Falta migrar, o la cuenta no es la que toca |
