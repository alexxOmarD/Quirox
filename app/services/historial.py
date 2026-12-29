"""Historial clínico en PDF (QRX-024, spec 002 N16).

Notas firmadas (sin borradores ni descartadas), cada una seguida de sus adendas; recetas y cirugías.
Todo en un solo orden cronológico. El PDF lo arma `pdf.render` (escapa cada valor) y lleva el
paciente y el folio en el pie de cada hoja. La descarga queda en la bitácora solo con ids.

El folio es un identificador del documento derivado del paciente; no es un folio oficial. Los
requisitos de la NOM-004 para el expediente no están verificados aquí: `IDEA.md` solo menciona la
norma sin detallarla.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from string import Template
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.acceso import Usuario
from app.models.agenda import Caso, Paciente
from app.models.expediente import Adenda, Consulta, Receta, RecetaMedicamento
from app.services import bitacora, libro, pdf, permisos
from app.services.auth import UsuarioSesion
from app.services.recetas import CAMPOS

ZONA = ZoneInfo("America/Mexico_City")


@dataclass(frozen=True)
class _Entrada:
    """Un bloque del historial. Se ordena por `fecha`; a igual fecha, por `id`."""

    fecha: datetime
    id: uuid.UUID
    html: str


def _fecha(momento: datetime | None) -> str:
    return "—" if momento is None else momento.astimezone(ZONA).strftime("%d/%m/%Y %H:%M")


def _valor(valor: object) -> str:
    """Un valor ya escapado y con las palabras largas cortadas donde no rompe una cantidad."""
    texto = "—" if valor is None or valor == "" else str(valor)
    return pdf.escapar(pdf.partir_palabras(texto))


def _fila(titulo: str, contenido: str) -> str:
    return (
        '<table width="100%" cellpadding="0" cellspacing="0"><tr>'
        f'<th width="24%">{pdf.escapar(titulo)}</th>'
        f'<td class="celda" width="76%">{contenido}</td></tr></table><br/>'
    )


def _bloque(nombre: str, momento: datetime, filas: list[str]) -> str:
    cabecera = f'<div class="chico"><b>{pdf.escapar(nombre)}</b> · {_fecha(momento)}</div><br/>'
    return cabecera + "".join(filas)


def _signos(nota: Consulta) -> str | None:
    partes = []
    if nota.ta_sistolica is not None and nota.ta_diastolica is not None:
        partes.append(f"TA {nota.ta_sistolica}/{nota.ta_diastolica}")
    medidas = (
        ("FC", nota.fc), ("FR", nota.fr), ("Temp", nota.temperatura), ("SpO2", nota.spo2),
        ("Peso kg", nota.peso_kg), ("Talla cm", nota.talla_cm), ("IMC", nota.imc),
    )  # fmt: skip
    partes += [f"{etiqueta} {valor}" for etiqueta, valor in medidas if valor is not None]
    return ", ".join(partes) or None


def _nota(nota: Consulta, medico: str, adendas: list[tuple[Adenda, str]]) -> list[_Entrada]:
    filas = [
        _fila("Médico", _valor(medico)),
        _fila("Signos", _valor(_signos(nota))),
        _fila("Diagnósticos", _valor(", ".join(nota.diagnosticos))),
        _fila("Exploración", _valor(nota.exploracion)),
        _fila("Observaciones", _valor(nota.observaciones)),
        _fila("Plan", _valor(nota.plan)),
    ]
    entradas = [_Entrada(nota.creada_en, nota.id, _bloque("Consulta", nota.creada_en, filas))]
    for adenda, autor in adendas:
        bloque = _fila("Adenda", _valor(adenda.texto)) + _fila(
            "Autor y fecha", _valor(f"{autor} · {_fecha(adenda.creada_en)}")
        )
        entradas.append(_Entrada(adenda.creada_en, adenda.id, bloque))
    return entradas


def _receta(receta: Receta, renglones: list[RecetaMedicamento]) -> _Entrada:
    medicamentos = "<br/>".join(
        _valor(" · ".join(getattr(m, campo) for campo in CAMPOS)) for m in renglones
    )
    estado = receta.estado.capitalize() + (" · CANCELADA" if receta.estado == "cancelada" else "")
    filas = [_fila("Medicamentos", medicamentos or _valor(None)), _fila("Estado", _valor(estado))]
    nombre = f"Receta {receta.folio}"
    return _Entrada(receta.emitida_en, receta.id, _bloque(nombre, receta.emitida_en, filas))


def _cirugia(caso: Caso) -> _Entrada:
    filas = [
        _fila("Procedimiento", _valor(caso.procedimiento)),
        _fila("Hospital", _valor(caso.hospital)),
        _fila("Estado", _valor(caso.estado.capitalize())),
    ]
    return _Entrada(caso.fecha, caso.id, _bloque("Cirugía", caso.fecha, filas))


def _notas(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> list[_Entrada]:
    """Solo `firmada` (N16): los borradores y las descartadas no salen."""
    filas = db.execute(
        select(Consulta, Usuario.nombre)
        .join(
            Usuario,
            (Usuario.id == Consulta.medico_id) & (Usuario.consultorio_id == Consulta.consultorio_id),
        )
        .where(
            Consulta.consultorio_id == quien.consultorio_id,
            Consulta.paciente_id == paciente_id,
            Consulta.estado == "firmada",
        )
    ).all()  # fmt: skip
    if not filas:
        return []
    adendas: dict[uuid.UUID, list[tuple[Adenda, str]]] = {}
    for adenda, autor in db.execute(
        select(Adenda, Usuario.nombre)
        .join(
            Usuario,
            (Usuario.id == Adenda.autor_id) & (Usuario.consultorio_id == Adenda.consultorio_id),
        )
        .where(
            Adenda.consultorio_id == quien.consultorio_id,
            Adenda.consulta_id.in_([n.id for n, _ in filas]),
        )
        .order_by(Adenda.creada_en, Adenda.id)
    ):  # fmt: skip
        adendas.setdefault(adenda.consulta_id, []).append((adenda, autor))
    entradas: list[_Entrada] = []
    for nota, medico in filas:
        entradas += _nota(nota, medico, adendas.get(nota.id, []))
    return entradas


def _recetas(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> list[_Entrada]:
    recetas = list(
        db.scalars(
            select(Receta).where(
                Receta.consultorio_id == quien.consultorio_id, Receta.paciente_id == paciente_id
            )
        )
    )
    renglones: dict[uuid.UUID, list[RecetaMedicamento]] = {r.id: [] for r in recetas}
    if renglones:
        for m in db.scalars(
            select(RecetaMedicamento)
            .where(
                RecetaMedicamento.consultorio_id == quien.consultorio_id,
                RecetaMedicamento.receta_id.in_(list(renglones)),
            )
            .order_by(RecetaMedicamento.orden)
        ):
            renglones[m.receta_id].append(m)
    return [_receta(r, renglones[r.id]) for r in recetas]


def _cirugias(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> list[_Entrada]:
    if not permisos.puede(quien.rol, "caso", "leer"):
        return []
    casos = db.scalars(
        select(Caso).where(
            Caso.consultorio_id == quien.consultorio_id, Caso.paciente_id == paciente_id
        )
    )
    return [_cirugia(c) for c in casos]


# Plantilla del historial (antes en app/templates/pdf/). Se rellena con `_rellenar`, que escapa cada
# valor igual que `pdf.render`, salvo un `pdf.Html`: un texto del expediente nunca llega como etiqueta.
_PLANTILLA_HISTORIAL = """<html>
<head>
<meta charset="utf-8">
<style>
  @page { size: letter; margin: 1.8cm 1.8cm 2.4cm 1.8cm; @frame pie { -pdf-frame-content: pie; left: 1.8cm; right: 1.8cm; bottom: 0.8cm; height: 1cm; } }
  body { font-family: Helvetica; font-size: 10.5pt; color: #111111; }
  h1 { font-size: 15pt; margin: 0; }
  th { background-color: #eeeeee; text-align: left; font-size: 8pt; padding: 4px; border: 1px solid #888888; vertical-align: top; }
  td, th { vertical-align: top; }
  .chico { font-size: 9pt; color: #444444; }
  .caja { border: 1px solid #888888; padding: 6px; }
  td.celda { font-size: 9pt; padding: 4px; border: 1px solid #888888; }
</style>
</head>
<body>
<h1>Historial clínico</h1>
<div class="chico">Folio ${folio} · Emitido ${emitido}</div>
<br/>
<table width="100%"><tr><td class="caja">
  Paciente: <b>${paciente_nombre}</b><br/>
  Fecha de nacimiento: ${nacimiento}<br/>
  Alergias: ${alergias}<br/>
  Antecedentes: ${antecedentes}
</td></tr></table>
<br/>
${entradas}
<div id="pie" class="chico">Historial clínico · Folio ${folio} · ${paciente_nombre} · Página <pdf:pagenumber/> de <pdf:pagecount/></div>
</body>
</html>
"""


def _rellenar(plantilla: str, **valores: object) -> str:
    seguros = {k: v if isinstance(v, pdf.Html) else pdf.escapar(v) for k, v in valores.items()}
    return Template(plantilla).substitute(seguros)


def _documento(paciente: Paciente, folio: str, entradas: list[_Entrada]) -> str:
    ordenadas = sorted(entradas, key=lambda e: (e.fecha, str(e.id)))
    nacimiento = paciente.nacimiento.strftime("%d/%m/%Y") if paciente.nacimiento else None
    return _rellenar(
        _PLANTILLA_HISTORIAL,
        paciente_nombre=paciente.nombre,
        nacimiento=nacimiento or "—",
        alergias=", ".join(paciente.alergias) or "Ninguna registrada",
        antecedentes=paciente.antecedentes or "—",
        folio=folio,
        emitido=_fecha(datetime.now(ZONA)),
        entradas=pdf.Html("".join(e.html for e in ordenadas)),
    )


def pdf_de(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> bytes:
    """El PDF del historial. `libro.NoEncontrado` si el paciente no es de este consultorio."""
    paciente = libro.paciente(db, quien, paciente_id)
    entradas = _notas(db, quien, paciente_id) + _recetas(db, quien, paciente_id)
    entradas += _cirugias(db, quien, paciente_id)
    folio = f"HC-{str(paciente_id)[:8].upper()}"
    contenido = pdf.html_a_pdf(_documento(paciente, folio, entradas))
    bitacora.registrar(db, quien, "historial.descargado", "paciente", paciente_id)
    return contenido
