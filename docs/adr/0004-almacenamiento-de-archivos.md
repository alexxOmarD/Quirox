# ADR 0004 · Almacenamiento de archivos: depósito privado detrás de una interfaz, entrega por URL firmada

- Status: proposed · Date: 2026-12-20 · Decider: crisMmolina

## Context
Quirox guarda archivos con datos de salud y fiscales: fotos y PDFs que sube el paciente por una liga pública (póliza, constancia fiscal), audios de dictado, y los PDF que genera (receta, historial). Restricciones:
- `PROJECT.md` principios 1 y 6: privado por omisión, aislado por consultorio, nada real en desarrollo.
- QRX-019: «el archivo nunca se sirve desde una URL pública sin firma» e «interfaz de almacenamiento con Fake (disco local en desarrollo)».
- Contrato de la spec 001: los archivos subidos nunca se sirven en el origen de la aplicación sin aislar (`attachment`, `nosniff`, `CSP: sandbox`).
- `marathon.md`: el estado vive fuera del proceso; RPO 1 h y RTO 4 h propuestos en `PROJECT.md`.
- El volumen es pequeño (un consultorio; archivos de hasta 10 MB **[propuesta]**).
- El proveedor de nube no está elegido y no hay precios verificados.

## Decision
1. **Una interfaz `Almacenamiento`** (`guardar`, `abrir`, `borrar`) en `app/services/almacenamiento.py`. Los servicios solo conocen una clave opaca y aleatoria generada en el servidor; nunca rutas, nombres del cliente ni datos del paciente en la clave.
2. **En producción, un depósito de objetos privado** compatible con el protocolo S3, sin acceso público ni listado, con cifrado en reposo y credenciales solo para la aplicación. **El proveedor concreto queda por elegir** con los requisitos de abajo.
3. **En desarrollo y pruebas, el Fake de disco local** con la misma interfaz y las mismas reglas de entrega.
4. **La entrega la hace siempre Quirox, no el depósito.** La API comprueba sesión, permiso, consultorio y escaneo `limpio`, y devuelve una URL con vencimiento corto ({vida url firmada}, 5 min **[propuesta]**) firmada con HMAC por la aplicación sobre el id del archivo y el vencimiento. Un servicio de descarga valida la firma, lee del depósito y responde con `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox`, `Cache-Control: no-store` y el tipo detectado al recibir. En producción ese servicio vive en un origen distinto al de la aplicación (por ejemplo un subdominio propio), sin cookies.
5. **Los metadatos viven en PostgreSQL** (`archivos`: clave, tamaño, tipo, SHA-256, escaneo) bajo RLS. El depósito no decide quién ve qué.
6. **Escaneo antimalware detrás de `EscanerDeArchivos`**, con Fake. El motor concreto queda por elegir.

**Requisitos para elegir proveedor (ninguno verificado todavía):** depósito privado por omisión; cifrado en reposo y en tránsito; control de acceso por credencial de aplicación; versionado o respaldo que cumpla el RPO; región y contrato de tratamiento de datos compatibles con la LFPDPPP **[sin verificar: qué exige la ley sobre la ubicación de los datos]**; costo medido, no supuesto.

## Alternatives
- **URL prefirmada del propio depósito**: evita que los bytes pasen por la aplicación, pero las cabeceras de aislamiento (en especial `CSP: sandbox`) dependen de lo que cada proveedor permita fijar **[sin verificar por proveedor]**, la descarga no pasa por nuestro control de escaneo y amarra las pruebas al proveedor. Se puede adoptar después si el volumen lo pide.
- **Disco persistente del servidor de la aplicación**: lo más simple, pero ata los archivos a una sola máquina, complica el respaldo y la restauración y no escala a más de una instancia. Queda como Fake de desarrollo.
- **Archivos dentro de PostgreSQL (`bytea`)**: un solo respaldo y RLS directo, pero infla la base y sus respaldos y hace más lentas las restauraciones (RTO). Aceptable solo como respaldo temporal si no hubiera depósito.
- **Depósito con URL pública difícil de adivinar**: descartado; viola QRX-019 y el principio 1.

## Consequences
- Fácil: cambiar de proveedor (copiar objetos por clave y cambiar configuración); probar todo con el Fake; un solo lugar donde se aplican permisos, cabeceras y bitácora de descargas.
- Difícil: los bytes pasan por la aplicación (ancho de banda y memoria: se transmite por partes, sin cargar el archivo entero); hay que operar un segundo origen y la llave HMAC (rotación: aceptar la anterior durante la vida de una URL); el respaldo son dos piezas (base y depósito) que hay que restaurar juntas y ensayar.
- Borrado: borrar un archivo es borrar el objeto y marcar `borrado_en`; con versionado en el depósito, el borrado definitivo depende de su política de retención (por definir junto con las preguntas de conservación de `spec.md`).
- Cómo revertir: implementar otra `Almacenamiento` y migrar objetos; las claves opacas no cambian. Pasar a URL prefirmada del depósito es un cambio interno del servicio de descarga.
- Pendiente para aceptar este ADR: proveedor y región, motor de escaneo, costo medido, y si hace falta cifrado adicional por la aplicación.
