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


def render(plantilla: str, **valores: object) -> str:
    """Rellena `app/templates/pdf/<plantilla>.html`: cada `${nombre}` se escapa, salvo un `Html`."""
    if not _NOMBRE.fullmatch(plantilla):
        raise ValueError("nombre de plantilla inválido")
    texto = (PLANTILLAS / f"{plantilla}.html").read_text(encoding="utf-8")
    seguros = {k: v if isinstance(v, Html) else escapar(v) for k, v in valores.items()}
    return Template(texto).substitute(seguros)


def _sin_recursos(uri: str, rel: str) -> None:
    """Un PDF de datos de salud no va a buscar archivos ni direcciones: nada se carga."""
    return


def html_a_pdf(documento: str) -> bytes:
    salida = io.BytesIO()
    resultado = pisa.CreatePDF(
        documento, dest=salida, encoding="utf-8", link_callback=_sin_recursos
    )
    if resultado.err:
        raise PdfFallido
    return salida.getvalue()
