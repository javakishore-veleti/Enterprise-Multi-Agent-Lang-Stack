import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_EPHEMERAL_DIR = _PROJECT_ROOT / "ephemeral_data" / "system_runtime_data"
_CHAT_HISTORY_DIR = Path.home() / "runtime_data" / "Enterprise_AI_HealthCare_Ontology_App" / "Datasets" / "Agents_History" / "Patients_Chats"


@lru_cache
def get_settings():
    shapes_dir = os.getenv("SHAPES_DIR", str(_PROJECT_ROOT / "shapes"))
    data_dir = os.getenv("DATA_DIR", str(_PROJECT_ROOT / "data"))
    reports_dir = os.getenv(
        "VALIDATION_REPORTS_DIR",
        str(_PROJECT_ROOT / "validation_reports"),
    )
    # warn: warnings/infos do not flip conforms=False (pySHACL allow_warnings)
    # strict: any Warning also fails conformance
    validation_mode = os.getenv("SHACL_VALIDATION_MODE", "warn").lower()
    if validation_mode not in ("warn", "strict"):
        validation_mode = "warn"

    return {
        "app_name": os.getenv("APP_NAME", "Healthcare Ontology API"),
        "app_version": os.getenv("APP_VERSION", "1.0.0"),
        "environment": os.getenv("ENVIRONMENT", "development"),
        "debug": os.getenv("DEBUG", "false").lower() == "true",
        "owl_file": os.getenv("OWL_FILE_PATH", "healthcare_ontology.owl"),
        "shapes_dir": shapes_dir,
        "data_dir": data_dir,
        "sample_instances_dir": str(Path(data_dir) / "sample_instances"),
        "validation_reports_dir": reports_dir,
        "embedding_sync_log_path": os.getenv(
            "EMBEDDING_SYNC_LOG_PATH",
            str(Path(data_dir) / "embedding_sync_log.json"),
        ),
        "cors_origins": [
            o.strip()
            for o in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:4200,http://127.0.0.1:4200",
            ).split(",")
            if o.strip()
        ],
        "shacl_validation_mode": validation_mode,
        "ollama_model": os.getenv("OLLAMA_MODEL", "qwen2.5:latest"),
        "embedding_model": os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest"),
        "neo4j_uri": os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        "neo4j_username": os.getenv("NEO4J_USERNAME", "neo4j"),
        "neo4j_password": os.getenv("NEO4J_PASSWORD", ""),
        "neo4j_database": os.getenv("NEO4J_DATABASE", "neo4j"),
        # Patient batch staging (v2). Defaults live under the user's home so the
        # app never writes inside the repository.
        "patients_default_staging_dir": os.getenv(
            "PATIENTS_STAGING_DIR",
            str(Path.home() / "runtime_data" / "Enterprise_AI_HealthCare_Ontology_App"
                / "Datasets" / "Raw" / "Patients_Data" / "Staging_Location"),
        ),
        "patients_archive_dir": os.getenv(
            "PATIENTS_ARCHIVE_DIR",
            str(Path.home() / "runtime_data" / "Enterprise_AI_HealthCare_Ontology_App"
                / "Archived" / "Raw" / "PatientsData" / "Neo4j-Ingest"),
        ),
        "patients_generation_jobs_dir": os.getenv(
            "PATIENTS_GENERATION_JOBS_DIR",
            str(Path.home() / "runtime_data" / "Enterprise_AI_HealthCare_Ontology_App"
                / "Datasets" / "Raw" / "Patients_Data" / "Generation_Jobs"),
        ),
        "patients_settings_path": str(Path(data_dir) / "patients_data_settings.json"),
        "owl_multi_million_file": os.getenv("OWL_MULTI_MILLION_FILE_PATH", "healthcare_ontology_multi_million.owl"),
        # Runtime system settings: store is "json" (default) or "db".
        "system_settings_store": os.getenv("SYSTEM_SETTINGS_STORE", "json").lower(),
        "system_settings_json_path": os.getenv(
            "SYSTEM_SETTINGS_JSON_PATH",
            str(_EPHEMERAL_DIR / "system_settings.json"),
        ),
        # One JSON file per populate job lives here (inside the gitignored runtime folder).
        "populate_jobs_dir": os.getenv("POPULATE_JOBS_DIR", str(_EPHEMERAL_DIR / "jobs")),
        "system_runtime_dir": os.getenv("SYSTEM_RUNTIME_DIR", str(_EPHEMERAL_DIR)),
        "chat_history_dir": os.getenv("CHAT_HISTORY_DIR", str(_CHAT_HISTORY_DIR)),
        "system_settings_db_path": os.getenv(
            "SYSTEM_SETTINGS_DB_PATH",
            str(_EPHEMERAL_DIR / "system_settings.db"),
        ),
        # Ollama install target: local (default), each_node, or dedicated_server.
        "ollama_deployment": os.getenv("OLLAMA_DEPLOYMENT", "local").lower(),
        "ollama_local_url": os.getenv("OLLAMA_LOCAL_URL", "http://127.0.0.1:11434"),
        "ollama_node_urls": [
            u.strip() for u in os.getenv("OLLAMA_NODE_URLS", "").split(",") if u.strip()
        ],
        "ollama_server_url": os.getenv("OLLAMA_SERVER_URL", ""),
        # Small model the install self-test pulls when a target lacks it (about 400 MB).
        "ollama_test_model": os.getenv("OLLAMA_TEST_MODEL", "qwen2.5:0.5b"),
        "api_key": os.getenv("API_KEY", ""),
        "log_level": os.getenv("LOG_LEVEL", "INFO"),
        "api_base_url": os.getenv("API_BASE_URL", "http://127.0.0.1:8000"),
        "project_root": str(_PROJECT_ROOT),
        "query_default_limit": int(os.getenv("QUERY_DEFAULT_LIMIT", "200")),
        "query_timeout_seconds": float(os.getenv("QUERY_TIMEOUT_SECONDS", "30")),
        "llm_rate_limit_per_minute": int(os.getenv("LLM_RATE_LIMIT_PER_MINUTE", "10")),
        "query_cache_ttl_seconds": float(os.getenv("QUERY_CACHE_TTL_SECONDS", "300")),
        "agent_max_retries": int(os.getenv("AGENT_MAX_RETRIES", "3")),
        "agent_force_hitl": os.getenv("AGENT_FORCE_HITL", "false").lower() == "true",
        # Enterprise
        "default_tenant_id": os.getenv("DEFAULT_TENANT_ID", "default"),
        "rbac_enabled": os.getenv("RBAC_ENABLED", "true").lower() == "true",
        "guardrails_enabled": os.getenv("GUARDRAILS_ENABLED", "true").lower() == "true",
        "cost_budget_usd_per_day": float(os.getenv("COST_BUDGET_USD_PER_DAY", "25")),
        "langchain_tracing": os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true",
        "langchain_api_key": os.getenv("LANGCHAIN_API_KEY", "") or os.getenv("LANGSMITH_API_KEY", ""),
        "langchain_project": os.getenv("LANGCHAIN_PROJECT", "healthcare-ontology-agents"),
        "langsmith_endpoint": os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com"),
        "otel_enabled": os.getenv("OTEL_ENABLED", "false").lower() == "true",
        "otel_service_name": os.getenv("OTEL_SERVICE_NAME", "healthcare-ontology-api"),
        "otel_exporter_otlp_endpoint": os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", ""),
        "otel_metrics_enabled": os.getenv("OTEL_METRICS_ENABLED", "true").lower() == "true",
    }
