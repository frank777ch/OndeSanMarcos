"""Configuración central del backend.

Lee variables de entorno (o un archivo `.env`) mediante pydantic-settings.
El flag `rag_use_mock` permite ejecutar todo el motor RAG de forma aislada,
sin LLM ni base vectorial externa (ideal para pruebas).
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes de la aplicación cargados desde el entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Aplicación ---
    app_name: str = "OndeSanMarcos RAG API"
    app_env: str = "development"
    cors_origins: str = "*"

    # --- Motor RAG ---
    rag_use_mock: bool = True
    rag_top_k: int = 4
    # Umbral mínimo de similitud (coseno) para conservar un fragmento. Calibrado
    # para embeddings densos Gemini (gemini-embedding-001, 768d) sobre pgvector,
    # donde las similitudes quedan comprimidas: las coincidencias reales puntúan
    # ~0.63–0.77 y el ruido puro ~0.50–0.57. 0.55 corta el suelo de ruido y los
    # fragmentos incidentales débiles conservando margen (>0.07) frente a la
    # mejor coincidencia legítima más baja observada (~0.63). El antiguo 0.12
    # estaba calibrado para el mock bag-of-words y no filtraba nada en producción.
    rag_score_threshold: float = 0.55
    # Umbral para admitir una pregunta sin palabras del campus (HU-45): se busca igual y se acepta
    # si el mejor fragmento publicado llega a este valor. Nunca se usa por debajo de
    # `rag_score_threshold`. Se calibra con `./scripts/dev.sh calibrate-scope` (preguntas de
    # `app/rag/scope_examples.json`); hay que recalibrar si cambia el modelo de embeddings.
    # Calibrado el 2026-11-30 con gemini-embedding-001 (768d): las ajenas llegan hasta 0.599 y las
    # del campus van de 0.584 a 0.702. Con 0.61 no se admite ninguna ajena y sí 16 de 22 del campus.
    rag_admit_threshold: float = 0.61

    # --- Pipeline de ingesta ---
    # Tamaño y solapamiento (en caracteres) de cada fragmento al trocear.
    rag_chunk_size: int = 400
    rag_chunk_overlap: int = 60
    # Carpeta con documentos fuente (.md/.txt). Vacío = usar el corpus en código.
    knowledge_sources_dir: str = ""

    # --- Proveedores reales (solo si rag_use_mock=False) ---
    llm_provider: str = ""
    llm_api_key: str = ""
    llm_model: str = ""

    # --- Embeddings reales (Gemini) ---
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768

    # --- Recuperación con pgvector (Postgres) ---
    # Cadena de conexión, ej. postgresql://usuario:clave@host:5432/base.
    # Vacío = sin base (recuperación local). Ver docker-compose.yml.
    database_url: str = ""
    # Segundos máximos para conectar a la base antes de devolver 503.
    db_connect_timeout: int = 3
    pgvector_table: str = "documents"
    pgvector_match_fn: str = "match_documents"
    # Caché en disco de los embeddings de documentos (evita gastar cuota de Gemini).
    embedding_cache_path: str = ".rag_cache/embeddings.jsonl"

    # --- Imágenes de los lugares (Garage u otro almacén compatible con S3) ---
    # Vacío `s3_endpoint_url` = sin almacén: la subida de imágenes responde 503.
    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "lugares"
    s3_region: str = "garage"
    # Dirección pública desde la que el navegador lee las imágenes (sin barra final).
    place_images_public_url: str = "http://localhost:3902"

    # --- Administrador inicial (se crea al arrancar si no existe) ---
    # Cambia la contraseña fuera de desarrollo. Vacío = no crear ninguno.
    admin_username: str = ""
    admin_password: str = ""

    # --- Sesión del administrador (HU-25) ---
    # Secreto con el que se firman los tokens (mínimo 32 caracteres; obligatoria).
    # Generar: python -c "import secrets; print(secrets.token_urlsafe(48))"
    jwt_secret: str = ""
    access_token_expire_minutes: int = 60

    @property
    def cors_origins_list(self) -> list[str]:
        """`cors_origins` como lista (separada por comas)."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Devuelve una instancia cacheada de la configuración."""
    return Settings()
