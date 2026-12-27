# PROJECT · Quirox (marathon mode)

> The project constitution. Humans change it by reviewed PR. uak reads the last block from the remote `main`.

## Purpose
Para el cirujano con práctica privada y su asistente: una sola ficha en tiempo real por paciente (cita, consulta, receta, cirugía, seguro, factura y pago), sin importar quién lo capturó. Resultado medible en el piloto: el caso de referencia de `IDEA.md` §3 corre de punta a punta, la caja cuadra todos los días y baja el tiempo administrativo de la asistente (meta por definir con el cliente). Producto real con usuarios, no hackathon.

## Non-negotiable principles
1. Secure and private by default: least privilege, personal data encrypted and minimized.
2. Nothing reaches `main` without green CI and human CODEOWNERS approval.
3. Every decision that is costly to reverse has an ADR.
4. El LLM nunca produce un número clave: montos, saldos, cortes, disponibilidad, IMC ni diagnósticos o dosis. Solo propone borradores que una persona acepta, y cada sugerencia queda en la bitácora.
5. Dinero siempre en enteros (centavos), nunca en flotantes.
6. Datos de salud sensibles (LFPDPPP 2025): aislamiento por consultorio en la base de datos, ningún dato de paciente en logs y ningún dato real en desarrollo ni pruebas.
7. Una nota clínica firmada no se edita: solo recibe adendas (NOM-004).

## Non-functional requirements (measurable)
| Attribute | Target | Measured by |
|---|---|---|
| Latency | p95 300 ms en `GET /api/citas` y `POST /api/solicitudes` (propuesta) | prueba de carga en CI |
| Availability | 99.5 % mensual (propuesta) | monitor externo de `/api/health` |
| Data | RPO 1 h · RTO 4 h (propuesta) | respaldo de PostgreSQL + restauración ensayada |
| Frontend | 200 KB de JS inicial · LCP 2.5 s en celular (propuesta) | Lighthouse CI |
| Coverage | 80 % en dominio y servicios; 100 % en libro, caja y trámites | pytest --cov |
| Cost | `<USD per 1k users/month>` | `<billing>` |

## Environments and ownership
| Env | URL | Deploys | Secrets in |
|---|---|---|---|
| dev | `<...>` | CI on merge | `<manager>` |
| prod | `<...>` | a human, via a semver release | `<manager>` |

CODEOWNERS: `<paths → people>` · On-call: `<person>` · Runbook: `docs/runbook.md`.

## Executable config
```text
Mode: marathon
Backlog-Proposed-Epoch: 0
Backlog-Approved: yes
Autonomy: yes
Auto-Merge: no
Review-Mode: claims
Plan-Channel: main
Freeze-Epoch: 0
Lease-Seconds: 14400
Review-Lease-Seconds: 86400
Events-Per-Session: 150
Checkpoint-Percent: 60
Merge-Lease-Seconds: 1800
Merge-Wait-Seconds: 180
Max-Parallel-Subagents: 3
Opus-Subagents-Per-Session: 4
Pace: auto
Subagent-Hard-Cap: 4
Strong-Hard-Cap: 4
Subagents-Per-Session: 60
Subagents-Per-Machine: 6
Subagent-Burst-Per-Minute: 6
Max-Worktree-Agents: 4
Blackbox: on
Live-URL: -
Additive-Paths: -
Test-First: yes
```
