# DESIGN · Quirox

> Escrito por `/uak-design-lock` a partir de la dirección que la persona eligió al ver las capturas (ronda R1, variante v3). Los cambios globales después del bloqueo piden una decisión humana (`uak decision`).

## Direction
- Name: `Ficha` · Intent: `Un paciente, una sola ficha: pantallas sólidas, redondeadas y tranquilas, que se leen de un vistazo en el celular del doctor y en la computadora de la asistente`
- The one memorable element: `La ficha numerada: filas con folio y número verde (01, 02…) como lámina de catálogo; todo lo demás es calma`
- References: `web/public/design-lock/direction/` (captura de la landing elegida, 1280 y 390). La persona no dio productos de referencia; `web/public/design-lock/refs/` queda vacío hasta que los dé.
- Excepción registrada: IDEA.md §0 fija tema claro como requisito del cliente. La persona eligió esta dirección oscura (`uak decision` de QRX-008). Si el cliente exige tema claro, hay que redefinir los tokens de color, con otra decisión humana.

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
| `--bg` | `#10151a` | page |
| `--surface` | `#1a222a` | the one container level |
| `--text` / `--text-2` | `#eef2f4` / `#9aa8b3` | body / secondary |
| `--accent` | `#6fd3b0` | the primary action and the brand moment, nothing else |
| `--accent-ink` | `#0b1a14` | text on the accent (contrast ≥ 4.5:1, `design-lint` checks it) |
| `--ok` / `--warn` / `--bad` | `#6fd3b0` / `#f0b35a` / `#f08a7e` | data states only |
| `--ok-ink` / `--warn-ink` / `--bad-ink` | `#08241a` / `#2a1a00` / `#2e0b07` | text on each state color (≥ 4.5:1) |
Disabled: `relleno --surface-2 con texto --text-2`; nunca el acento con opacidad baja.
Además: `--surface-2` (`#222d37`) para controles y bloques secundarios y `--line` (`#2c3a46`) para filetes. `--ok` coincide con el acento; el significado lo da el texto de la insignia, no solo el color.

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
| Landing | `landing-story` | la ficha numerada SOL-000123 como captura real del producto |
Pantallas de `IDEA.md` sin bloquear → receta: solicitudes de la asistente → list · expediente y receta → detail · documentos del paciente (liga pública) → flow · cobros y corte de caja → list + detail · bitácora → list · usuarios e invitaciones → list + flow.

## AI tells we refuse
- A colored side stripe on rows or cards · a card inside a card · a grid of equal boxes
- Purple-blue gradients, glass on every surface, emoji as icons, tracked-out uppercase eyebrows over every heading
- Three equal pricing or feature cards · every label in the same weight · `demo:`, `undefined` or raw IDs on screen
- Un solo botón primario por vista; el resto es secundario o fantasma
- Neones, resplandores y degradados de color: la luz viene de la superficie, no de un halo
- Datos clínicos o de dinero en el color de acento solo para decorar: el color de estado significa un estado
