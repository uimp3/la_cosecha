from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    admin_nombre: str
    admin_correo: str
    admin_contrasena: str
    cors_origins: list[str] = ["http://127.0.0.1:5500", "http://localhost:5500"]
    echo_sql: bool = False
    zona_horaria_horas: int = -5
    login_rate_limit: str = "5/minute"
    trust_proxy_headers: bool = True
    distriofertas_url: str = "https://distriofertas.com.co/api"
    distriofertas_timeout_segundos: float = 30

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()