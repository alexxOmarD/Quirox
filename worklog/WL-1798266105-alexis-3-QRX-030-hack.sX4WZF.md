# worklog/WL-1798266105-alexis-3-QRX-030-hack.sX4WZF.md · QRX-030

## Live summary
- Done: núcleo TOTP (RFC 6238, ventana ±1) con 9 pruebas
- Decision: TOTP con hmac de la stdlib; cryptography y segno por decisión; pide amendar Paths (mensaje #114)
- Why: el 2FA toca login, modelo, config y migración fuera de Paths; la guardia bloquea uv add
- Failing: ninguno
- Commands: bash .uak/bin/q uv run pytest -q app/tests/test_dos_pasos.py
- Next: tras amend de Paths e instalación de cryptography y segno: migración, modelo, boleto 2FA, códigos de respaldo y gate T1

## History
- 1798266105 | CLAIMED | alexis-3 | claim; next: escribir la verificación TOTP con un reloj falso | Harness: unknown | Model: unknown
- 1798266196 | CLAIMED | alexis-3 | pending decision QRX-030-1798266196; option: Agregar cryptography (cifra el secreto TOTP, Apache-2.0/BSD) y segno (QR en Python puro, BSD-3); TOTP con hmac de la stdlib probado con los vectores del RFC 6238; Why: el secreto TOTP debe ir cifrado (plan 001); stdlib evita pyotp | Harness: unknown | Model: unknown
- 1798266226 | CLAIMED | alexis-3 | checkpoint; next: tras amend de Paths e instalación de cryptography y segno: migración, modelo, boleto 2FA, códigos de respaldo y gate T1 | Harness: unknown | Model: unknown
