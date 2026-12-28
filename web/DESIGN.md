# DESIGN · Quirox

> Escrito por `/uak-design-lock` a partir de la dirección que la persona eligió al ver las capturas (ronda R1, variante v3). Los cambios globales después del bloqueo piden una decisión humana (`uak decision`).

## Direction
- Name: `Ficha` · Intent: `Un paciente, una sola ficha: pantallas sólidas, redondeadas y tranquilas, que se leen de un vistazo en el celular del doctor y en la computadora de la asistente`
- The one memorable element: `La ficha numerada: filas con folio y número azul (01, 02…) como lámina de catálogo; todo lo demás es calma`
- References: `web/public/design-lock/direction/` (captura de la landing elegida, 1280 y 390). La persona no dio productos de referencia; `web/public/design-lock/refs/` queda vacío hasta que los dé.
- Tema claro, requisito del cliente (IDEA.md §0). La persona eligió la paleta «Azul quirófano» al ver dos opciones en capturas (`uak decision` de QRX-040). No hay modo oscuro.

## Type
- Families: display `M PLUS Rounded 1c` 700 · body `Karla` 400 y 600
- Scale (px, ratio ≥ 1.25, 6 steps at most): `12 / 16 / 20 / 25 / 32 / 40`
- Body: `16` px · line height `1.5` · hero display `48` px · tabular figures for numbers: yes
- Las fuentes se piden a Google Fonts desde `index.css`; sin red cae a las del sistema. Alojarlas en el proyecto para uso sin conexión es una tarea de la PWA (QRX-027).

## Space and shape
- Spacing scale (px): `4 / 8 / 12 / 16 / 24 / 32 / 48 / 64` (3 a 4 pasos por pantalla)
- Radius family: `8 / 16 / 24` · elevation: one level (`--shadow-1`, solo en lo que flota), hairlines `1px --color-line`
- Content width `1280` px · side panel `352` px (22 rem)

## Color (tokens in `web/src/index.css`)
| Token | Value | Job |
|---|---|---|
| `--bg` | `#eaf1f7` | page |
| `--surface` | `#ffffff` | the one container level |
| `--text` / `--text-2` | `#0f1f33` / `#465a70` | body / secondary |
| `--accent` | `#1a56a6` | the primary action and the brand moment, nothing else |
| `--accent-ink` | `#ffffff` | text on the accent (contrast ≥ 4.5:1, `design-lint` checks it) |
| `--ok` / `--warn` / `--bad` | `#1f7a4d` / `#f3b84b` / `#b3261e` | data states only |
| `--ok-ink` / `--warn-ink` / `--bad-ink` | `#ffffff` / `#2a1a00` / `#ffffff` | text on each state color (≥ 4.5:1) |
Disabled: `relleno --surface-2 con texto --text-2`; nunca el acento con opacidad baja.
Además: `--surface-2` (`#dfe9f2`) para controles y bloques secundarios y `--line` (`#c6d5e2`) para filetes. El acento (azul) no se usa para estados; el significado lo da el texto de la insignia, no solo el color. `--warn` es solo relleno: como texto sobre claro no se lee.

## Shell (owned by the design lock task)
- `AppShell` · `NavBar` (marca, `píldora segmentada` para las vistas, 6 entradas como máximo y el resto en «Más») · `PageHeader` · `PageLayout`
- Debajo de 1024 px: `la navegación pasa a una barra inferior con icono y etiqueta (64 px de alto, respeta el área segura)`, con 4 vistas y «Más»
- Qué va en la barra se decide en `App.tsx` (`EN_LA_BARRA`): escritorio → Agenda, Solicitudes, Pendientes, Pacientes, Consulta, Cirugías · celular → Agenda, Pacientes, Consulta, Cirugías. Una función nueva cae sola en «Más». Las páginas del paciente (`DEL_PACIENTE`) no salen en el menú
- `App.tsx` pone cada vista dentro de `AppShell`. Una función es `web/src/features/<nombre>/index.tsx` con `export default`, `title`, `icon` y `order`; ninguna arma su propio encabezado ni navegación.
- Kit en `web/src/lib/ui/`: `Button`, `Surface`, `Chip`, `DataBadge` (estados de negocio → tono), `Stat`, `Legend`, `SectionHeader`, `PageHeader`, `PageLayout`, `NavBar`, `AppShell`. `sm` y `md` donde aplica.
- Un estado nuevo (de cita, cobro, documento) se agrega en `DataBadge`, no en cada pantalla.

## Screens: one recipe and one hero each
| Screen | Recipe (skill `product-ui` §2) | Hero |
|---|---|---|
| Agenda de la asistente (`#/agenda`) | calendar (cuadrícula semanal + panel «Por atender») | la cuadrícula de la semana y los bloques de cita por estado |
| Nota de consulta, celular (`#/nota`) | flow (una columna) | el botón «Dictar nota» y los signos vitales que se llenan solos |
| Ficha del paciente (`#/paciente`) | detail (historia + resumen) | la historia con su insignia de estado y el saldo por cobrar |
| Entrada (sin sesión, en cualquier liga) | flow (una columna angosta, sin barra) | el formulario de entrada |
| Landing | `landing-story` | la ficha numerada SOL-000123 como captura real del producto |
Pantallas de `IDEA.md` sin bloquear → receta: solicitudes de la asistente → list · expediente y receta → detail · documentos del paciente (liga pública) → flow · cobros y corte de caja → list + detail · bitácora → list · usuarios e invitaciones → list + flow.

## AI tells we refuse
- A colored side stripe on rows or cards · a card inside a card · a grid of equal boxes
- Purple-blue gradients, glass on every surface, emoji as icons, tracked-out uppercase eyebrows over every heading
- Three equal pricing or feature cards · every label in the same weight · `demo:`, `undefined` or raw IDs on screen
- Un solo botón primario por vista; el resto es secundario o fantasma
- Neones, resplandores y degradados de color: la luz viene de la superficie, no de un halo
- Datos clínicos o de dinero en el color de acento solo para decorar: el color de estado significa un estado
