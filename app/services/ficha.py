"""Ficha única del paciente (IDEA.md §1): un renglón por hecho, de todos los módulos, por fecha.

Cada renglón dice quién lo capturó solo si quedó registrado: en la propia fila o, si la tabla no
lo guarda, en la línea de la bitácora que escribió su creación. Lo que no tiene registro se queda
sin nombre; el médico de una cita o de una cirugía no es quien la capturó.
"""

import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.acceso import Usuario
from app.models.agenda import Caso, Cita, Paciente, Poliza, Sede, Solicitud
from app.models.cobros import Factura, Tramite, TramiteHistorial
from app.models.expediente import Adenda, Consulta, Documento, Receta, RecetaMedicamento
from app.models.sistema import Bitacora
from app.services import libro, permisos
from app.services.auth import UsuarioSesion

# La acción de la bitácora que registra la creación. Otra acción (revisar, descargar) no cuenta.
ALTAS = {
    "cita": "cita.creada",
    "caso": "cirugia.registrada",
    "documento": "documento.subido",
    "factura": "factura.registrada",
}
DOCUMENTOS = {
    "poliza": "Póliza",
    "constancia_fiscal": "Constancia de situación fiscal",
    "identificacion": "Identificación",
    "estudio": "Estudio",
    "consentimiento": "Consentimiento",
    "otro": "Documento",
}
MODALIDADES = {
    "pago_directo": "Pago directo",
    "programacion": "Programación",
    "reembolso": "Reembolso",
}


@dataclass(frozen=True)
class Evento:
    id: uuid.UUID
    tipo: str
    fecha: datetime
    titulo: str
    detalle: str | None = None
    estado: str | None = None
    monto_centavos: int | None = None
    capturo: uuid.UUID | None = None
    por_el_paciente: bool = False
    reviso: uuid.UUID | None = None


@dataclass(frozen=True)
class Ficha:
    paciente: Paciente
    aseguradoras: list[str]
    saldo_centavos: int
    saldo_aseguradora_centavos: int
    a_favor_centavos: int
    eventos: list[Evento]
    nombres: dict[uuid.UUID, str]


def _juntar(*partes: str | None) -> str | None:
    return " · ".join(p for p in partes if p) or None


class _Lector:
    """Las lecturas de un paciente; todas con su consultorio y su paciente en el WHERE."""

    def __init__(self, db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> None:
        self.db, self.consultorio, self.paciente = db, quien.consultorio_id, paciente_id
        self.libro = libro.consultar(db, quien, paciente_id)
        self.quien = quien

    def _de(self, modelo):
        return select(modelo).where(
            modelo.consultorio_id == self.consultorio, modelo.paciente_id == self.paciente
        )

    def _altas(self, recurso: str, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
        filas = self.db.execute(
            select(Bitacora.recurso_id, Bitacora.usuario_id).where(
                Bitacora.consultorio_id == self.consultorio,
                Bitacora.accion == ALTAS[recurso],
                Bitacora.recurso_tipo == recurso,
                Bitacora.recurso_id.in_(list(ids)),
            )
        )
        return {f.recurso_id: f.usuario_id for f in filas}

    def solicitudes(self) -> list[Evento]:
        return [
            Evento(
                s.id, "solicitud", s.creada_en, f"Solicitud {s.folio}", s.motivo, s.estado,
                por_el_paciente=True,
            )
            for s in self.db.scalars(self._de(Solicitud))
        ]  # fmt: skip

    def citas(self) -> list[Evento]:
        filas = self.db.execute(
            self._de(Cita)
            .join(Sede, (Sede.id == Cita.sede_id) & (Sede.consultorio_id == Cita.consultorio_id))
            .add_columns(Sede.nombre)
        ).all()
        altas = self._altas("cita", [c.id for c, _ in filas])
        return [
            Evento(
                c.id, "cita", c.inicio, "Cita", _juntar(c.tipo.capitalize(), sede), c.estado,
                capturo=altas.get(c.id),
            )
            for c, sede in filas
        ]  # fmt: skip

    def consultas(self) -> list[Evento]:
        """Sin las descartadas (spec 002, N14); cada adenda es de quien la escribió."""
        notas = list(self.db.scalars(self._de(Consulta).where(Consulta.estado != "descartada")))
        adendas = self.db.scalars(
            select(Adenda).where(
                Adenda.consultorio_id == self.consultorio,
                Adenda.consulta_id.in_([n.id for n in notas]),
            )
        )
        return [
            Evento(
                n.id, "consulta", n.creada_en, "Consulta", _juntar(*n.diagnosticos), n.estado,
                capturo=n.medico_id,
            )
            for n in notas
        ] + [
            Evento(a.id, "adenda", a.creada_en, "Adenda a la nota", capturo=a.autor_id)
            for a in adendas
        ]  # fmt: skip

    def recetas(self) -> list[Evento]:
        recetas = list(self.db.scalars(self._de(Receta)))
        medicamentos = defaultdict(list)
        for m in self.db.scalars(
            select(RecetaMedicamento)
            .where(
                RecetaMedicamento.consultorio_id == self.consultorio,
                RecetaMedicamento.receta_id.in_([r.id for r in recetas]),
            )
            .order_by(RecetaMedicamento.orden)
        ):
            medicamentos[m.receta_id].append(m.generico)
        return [
            Evento(
                r.id, "receta", r.emitida_en, f"Receta {r.folio}",
                ", ".join(medicamentos[r.id]) or None, r.estado, capturo=r.medico_id,
            )
            for r in recetas
        ]  # fmt: skip

    def cirugias(self) -> list[Evento]:
        casos = list(self.db.scalars(self._de(Caso)))
        altas = self._altas("caso", [c.id for c in casos])
        return [
            Evento(
                c.id, "cirugia", c.fecha, c.procedimiento, c.hospital, c.estado,
                capturo=altas.get(c.id),
            )
            for c in casos
        ]  # fmt: skip

    def tramites(self) -> list[Evento]:
        tramites = list(self.db.scalars(self._de(Tramite)))
        inicio: dict[uuid.UUID, TramiteHistorial] = {}
        for h in self.db.scalars(
            select(TramiteHistorial)
            .where(
                TramiteHistorial.consultorio_id == self.consultorio,
                TramiteHistorial.tramite_id.in_([t.id for t in tramites]),
            )
            .order_by(TramiteHistorial.en, TramiteHistorial.id)
        ):
            inicio.setdefault(h.tramite_id, h)
        return [
            Evento(
                t.id, "seguro", alta.en if (alta := inicio.get(t.id)) else t.estado_desde,
                f"Trámite con {t.aseguradora}",
                _juntar(MODALIDADES[t.modalidad], t.folio and f"Folio {t.folio}"), t.estado,
                capturo=alta and alta.por,
            )
            for t in tramites
        ]  # fmt: skip

    def documentos(self) -> list[Evento]:
        documentos = list(self.db.scalars(self._de(Documento)))
        altas = self._altas("documento", [d.id for d in documentos])
        return [
            Evento(
                d.id, "documento", d.creado_en, DOCUMENTOS[d.tipo], d.motivo_rechazo,
                d.estado.replace(" ", "_"), capturo=altas.get(d.id),
                por_el_paciente=d.canal == "liga", reviso=d.revisado_por,
            )
            for d in documentos
        ]  # fmt: skip

    def facturas(self) -> list[Evento]:
        facturas = list(self.db.scalars(self._de(Factura)))
        altas = self._altas("factura", [f.id for f in facturas])
        return [
            Evento(
                f.id, "factura", f.creada_en, "Factura", f"Folio fiscal {f.uuid_fiscal}",
                monto_centavos=f.total_centavos, capturo=altas.get(f.id),
            )
            for f in facturas
        ]  # fmt: skip

    def cobros(self) -> list[Evento]:
        """Los montos salen del libro: aquí no se vuelve a calcular ningún saldo."""
        titulos = libro.titulos_de_origen(self.db, self.quien, self.libro.cargos)
        eventos = [
            Evento(
                c.id, "cargo", c.creado_en, "Cargo", titulos[c.origen_id][0],
                monto_centavos=sum(map(libro.importe, self.libro.de_cargo(c.id))),
                capturo=c.creado_por,
            )
            for c in self.libro.cargos
        ]  # fmt: skip
        vigentes = {p.id for p in self.libro.vigentes(self.libro.pagos)}
        for p in self.libro.pagos:
            reverso = p.revierte_id is not None
            eventos.append(
                Evento(
                    p.id, "pago", p.recibido_en, "Reverso de pago" if reverso else "Pago",
                    _juntar(p.forma.capitalize(), p.motivo),
                    "reverso" if reverso else None if p.id in vigentes else "revertido",
                    monto_centavos=p.monto_centavos, capturo=p.recibido_por,
                )
            )  # fmt: skip
        return eventos


# Qué permiso de lectura pide cada grupo de renglones: quien no lo tiene no lo ve.
_GRUPOS: tuple[tuple[str, Callable[[_Lector], list[Evento]]], ...] = (
    ("solicitud", _Lector.solicitudes),
    ("cita", _Lector.citas),
    ("consulta", _Lector.consultas),
    ("receta", _Lector.recetas),
    ("caso", _Lector.cirugias),
    ("tramite", _Lector.tramites),
    ("documento", _Lector.documentos),
    ("factura", _Lector.facturas),
    ("cargo_pago", _Lector.cobros),
)


def leer(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> Ficha:
    """Todo lo del paciente, del hecho más antiguo al más nuevo. `libro.NoEncontrado` si no es suyo."""
    paciente = libro.paciente(db, quien, paciente_id)
    lector = _Lector(db, quien, paciente_id)
    eventos = [
        evento
        for recurso, leer_grupo in _GRUPOS
        if permisos.puede(quien.rol, recurso, "leer")
        for evento in leer_grupo(lector)
    ]
    saldos = {
        s["responsable"]: s["saldo_centavos"]
        for s in lector.libro.por_responsable(lector.libro.lineas)
    }
    aseguradoras = db.scalars(
        select(Poliza.aseguradora)
        .where(Poliza.consultorio_id == quien.consultorio_id, Poliza.paciente_id == paciente_id)
        .distinct()
        .order_by(Poliza.aseguradora)
    )
    # También las cuentas dadas de baja: lo que capturaron sigue siendo suyo.
    usuarios = db.execute(
        select(Usuario.id, Usuario.nombre).where(Usuario.consultorio_id == quien.consultorio_id)
    )
    return Ficha(
        paciente=paciente,
        aseguradoras=list(aseguradoras),
        saldo_centavos=sum(saldos.values()),
        saldo_aseguradora_centavos=saldos["aseguradora"],
        a_favor_centavos=sum(f["saldo_centavos"] for f in lector.libro.a_favor()),
        eventos=sorted(eventos, key=lambda e: (e.fecha, e.tipo, str(e.id))),
        nombres={u.id: u.nombre for u in usuarios},
    )
