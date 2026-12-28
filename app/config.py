from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    """Configuración leída del entorno o de `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,  # un valor inválido puede ser una URL con su contraseña
    )

    # Dueño de las tablas: solo migraciones y datos semilla. Coincide con docker-compose.yml.
    database_url: str = "postgresql+psycopg://quirox:quirox@localhost:5432/quirox"

    # Con la que atiende la aplicación: una cuenta que solo es miembro de `quirox_app` (ADR 0003).
    app_database_url: str | None = None

    # Único `Origin` que puede escribir, sin diagonal final. Por omisión, el de Vite en desarrollo.
    origen_app: str = "http://localhost:5173"
    # Proxies de confianza delante de la aplicación. 0: se ignora `X-Forwarded-For`.
    saltos_proxy: int = Field(default=0, ge=0)

    # Parámetros de la spec 001 (propuestos, sin confirmar).
    login_intentos: int = Field(default=5, gt=0)
    login_ventana_min: int = Field(default=15, gt=0, le=1440)
    login_bloqueo_min: int = Field(default=15, gt=0, le=1440)
    login_techo_ip: int = Field(default=30, gt=0)
    login_techo_cuenta: int = Field(default=20, gt=0)
    login_demora_s: float = Field(default=5, ge=0)
    sesion_inactividad_h: int = Field(default=12, gt=0)
    sesion_vida_dias: int = Field(default=7, gt=0)
    contrasena_minima: int = Field(default=12, ge=12)
    # Contraseñas que cada proceso calcula a la vez; cada una ocupa unos 64 MB (Argon2id).
    contrasenas_simultaneas: int = Field(default=4, gt=0, le=16)

    # Segundo paso (spec 001 T1-T5, propuesto). La llave cifra el secreto TOTP: 32 bytes en base64.
    # Sin llave el segundo paso no se puede activar ni verificar (falla cerrado).
    llave_dos_pasos: str | None = None
    # Mientras sea False, un médico sin TOTP entra como antes; en producción se enciende (T1).
    exigir_dos_pasos: bool = False
    boleto_vida_min: int = Field(default=5, gt=0, le=60)
    boleto_intentos: int = Field(default=5, gt=0)

    # Avisos push (QRX-027): llave privada VAPID, 32 bytes en base64url. Sin ella no se envía nada y
    # el aviso queda dentro de la app. El contacto que ven los proveedores es `origen_app`.
    vapid_llave_privada: str | None = None

    # `/api/docs` solo en desarrollo: API_DOCS=true.
    api_docs: bool = False

    @field_validator("database_url", "app_database_url")
    @classmethod
    def use_psycopg(cls, url: str | None) -> str | None:
        """Render y otros entregan `postgresql://`; aquí el driver es psycopg 3."""
        if not url:
            return url
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+psycopg://" + url.removeprefix(prefix)
        # Con un `@` de más, parte de la contraseña se leería como servidor o base, y saldría en
        # los errores de conexión.
        try:
            make_url(url)
            valida = url.count("@") <= 1
        except (ArgumentError, ValueError):
            valida = False
        if not valida:
            raise ValueError(
                "la URL de la base está mal escrita; los símbolos de la contraseña van"
                " codificados (@ es %40, / es %2F, : es %3A)"
            ) from None
        return url


settings = Settings()
