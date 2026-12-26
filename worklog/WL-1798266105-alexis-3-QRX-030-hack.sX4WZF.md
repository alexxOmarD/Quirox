# worklog/WL-1798266105-alexis-3-QRX-030-hack.sX4WZF.md · QRX-030

## Live summary
- Done: Claim created; implementation pending
- Decision: Own branch and worktree
- Why: Parallel work without touching the main checkout
- Failing: No validation run yet
- Commands: `uv run pytest -q app/tests/test_dos_pasos.py && npm --prefix web run build && bash .uak/bin/design-lint`
- Next: escribir la verificación TOTP con un reloj falso

## History
- 1798266105 | CLAIMED | alexis-3 | claim; next: escribir la verificación TOTP con un reloj falso | Harness: unknown | Model: unknown
- 1798266196 | CLAIMED | alexis-3 | pending decision QRX-030-1798266196; option: Agregar cryptography (cifra el secreto TOTP, Apache-2.0/BSD) y segno (QR en Python puro, BSD-3); TOTP con hmac de la stdlib probado con los vectores del RFC 6238; Why: el secreto TOTP debe ir cifrado (plan 001); stdlib evita pyotp | Harness: unknown | Model: unknown
