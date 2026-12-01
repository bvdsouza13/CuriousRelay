from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class IntegrationSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RELAY_", extra="ignore")
    catalog_external_enabled: bool = False
    learner_graph_enabled: bool = False
    embedding_destinations: dict[str, dict] = Field(default_factory=dict)
    neo4j_uri: str = ""
    neo4j_user: str = "neo4j"
    neo4j_password: str = Field(default="", repr=False)
    neo4j_database: str = "neo4j"
    pinecone_api_key: str = Field(default="", repr=False)
    pinecone_host: str = ""
    openai_api_key: str = Field(default="", repr=False)
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = Field(default=1536, ge=1)
    generation_model: str = ""  # An explicit model is required; no silently changing generation default.

    def availability(self) -> dict:
        missing = []
        for name in ("neo4j_uri", "neo4j_password", "pinecone_api_key", "pinecone_host", "openai_api_key"):
            if not getattr(self, name):
                missing.append(name)
        if not self.catalog_external_enabled:
            missing.append("catalog_external_enabled")
        return {
            "configured": not missing,
            "live_verified": False,
            "missing_configuration": missing,
            "generation_configured": bool(self.generation_model),
            "private_data_processing": "disabled",
            "household_instructional_processing": "explicit_exact_version_grants_only",
        }
