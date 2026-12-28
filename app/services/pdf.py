"""HTML → PDF compartido: la receta (QRX-017), y después el historial (QRX-024) y el informe.

Quien escribe una plantilla no escapa nada: `render` escapa todo valor que recibe, y solo deja
pasar tal cual un `Html`, que es lo que arma este módulo con `escapar`. Así un texto del paciente o
del médico nunca llega como etiqueta, y el render no tiene a qué recurso externo ir a buscar.

Las plantillas usan tablas: xhtml2pdf no entiende flex ni grid (ADR 0001).
"""

import html
import io
import logging
import re
from pathlib import Path
from string import Template

from xhtml2pdf import pisa
from xhtml2pdf.config.resources import ResourceAccessPolicy

PLANTILLAS = Path(__file__).resolve().parent.parent / "templates" / "pdf"
_NOMBRE = re.compile(r"[a-z][a-z0-9_]{0,40}")

# xhtml2pdf cita en sus avisos el fragmento que no pudo leer: puede ser texto clínico (P7).
_registro = logging.getLogger("xhtml2pdf")
_registro.propagate = False
_registro.setLevel(logging.CRITICAL)
_registro.addHandler(logging.NullHandler())


class Html(str):
    """Texto que ya es HTML válido y escapado; lo único que `render` no vuelve a escapar."""


class PdfFallido(Exception):
    pass


def escapar(valor: object) -> str:
    return html.escape(str(valor), quote=True)


def partir_palabras(texto: str, maximo: int = 16) -> str:
    """Deja que el PDF corte las palabras muy largas sin partir cantidades ni unidades.

    Solo se tocan las palabras de más de `maximo` letras: primero tras `/ , ; -`, y lo que siga
    largo y sin dígitos en trozos. Una palabra con dígitos (`12.5`, `0.4 mL`) no se parte por dentro.
    """

    def palabra(p: str) -> str:
        if len(p) <= maximo:
            return p
        piezas = re.sub(r"([/,;-])(?=\S)", r"\1 ", p).split(" ")
        salida = []
        for pieza in piezas:
            if len(pieza) > maximo and not re.search(r"\d", pieza):
                salida += [pieza[i : i + maximo] for i in range(0, len(pieza), maximo)]
            else:
                salida.append(pieza)
        return " ".join(salida)

    return re.sub(r"\S+", lambda m: palabra(m.group()), texto)


def render(plantilla: str, **valores: object) -> str:
    """Rellena `app/templates/pdf/<plantilla>.html`: cada `${nombre}` se escapa, salvo un `Html`."""
    if not _NOMBRE.fullmatch(plantilla):
        raise ValueError("nombre de plantilla inválido")
    texto = (PLANTILLAS / f"{plantilla}.html").read_text(encoding="utf-8")
    seguros = {k: v if isinstance(v, Html) else escapar(v) for k, v in valores.items()}
    return Template(texto).substitute(seguros)


# Un PDF de datos de salud no va a buscar archivos ni direcciones: ni red, ni disco (`base_dir=None`
# niega toda lectura local). El `link_callback` solo no basta: devolver `None` deja el URI como está.
_POLITICA = ResourceAccessPolicy(
    allow_remote=False,
    base_dir=None,
    max_resource_bytes=0,
    max_render_seconds=10,
    max_document_bytes=1_000_000,
)


def _sin_recursos(uri: str, rel: str) -> str:
    return "data:,"


def html_a_pdf(documento: str) -> bytes:
    salida = io.BytesIO()
    resultado = pisa.CreatePDF(
        documento,
        dest=salida,
        encoding="utf-8",
        link_callback=_sin_recursos,
        resource_policy=_POLITICA,
    )
    if resultado.err:
        raise PdfFallido
    return salida.getvalue()
