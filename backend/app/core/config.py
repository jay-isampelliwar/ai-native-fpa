"""Settings read from the environment and the .env file."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    """Values the app needs at runtime, loaded once from env or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        )

    OPENAI_API_KEY: SecretStr
    CHAT_MODEL: str = "gpt-5.6-luna"
    CHAT_REASONING_EFFORT: str | None = "none"
    DATABASE_URL: str | None = None
    JWT_SECRET: SecretStr
    TOKEN_TTL_MINUTES: int = 60 * 24 * 7
    COOKIE_SECURE: bool = False

    REDIS_URL: str
    REDIS_BLOCK_MS: int = 5000
    OUTBOX_IDLE_SLEEP_SECONDS: float = 1
    RUN_SWEEP_INTERVAL_SECONDS: float = 30
    REDIS_MEMORY_STREAM: str = "ai-native-fpa:memory"
    REDIS_MEMORY_CONSUMER_GROUP: str = "memory-workers"
    REDIS_CONSUMER_PRUNE_AFTER_SECONDS: int = 3600
    MEMORY_WORKER_BATCH_SIZE: int = 10
    MEMORY_WORKER_RETRY_LIMIT: int = 5
    MEMORY_WORKER_CLAIM_AFTER_SECONDS: int = 300
    REDIS_RUN_STREAM: str = "ai-native-fpa:runs"
    REDIS_RUN_CONSUMER_GROUP: str = "agent-workers"
    REDIS_RUN_CHANNEL_PREFIX: str = "ai-native-fpa:run"
    RUN_WORKER_CONCURRENCY: int = 8
    RUN_MAX_ATTEMPTS: int = 3
    RUN_HEARTBEAT_SECONDS: int = 10
    RUN_STALE_AFTER_SECONDS: int = 60
    RUN_RESEND_AFTER_SECONDS: int = 30
    RUN_CLAIM_AFTER_SECONDS: int = 30
    RUN_EVENTS_KEEP_HOURS: int = 24
    MEMORY_MODEL: str = "gpt-4o-mini"
    INTENT_MODEL: str = "gpt-4o-mini"
    INTENT_TIMEOUT_SECONDS: float = 5

    TURN_TIMEOUT_SECONDS: float = 90
    TOOL_TIMEOUT_SECONDS: float = 10
    TOOL_RETRY_ATTEMPTS: int = 3
    TOOL_RETRY_BASE_SECONDS: float = 0.5
    MIN_RETRY_SECONDS: float = 2
    DB_STATEMENT_TIMEOUT_MS: int = 8000
    DB_CONNECT_TIMEOUT_SECONDS: int = 5

    MAX_MODEL_CALLS: int = 12
    MAX_TOOL_CALLS: int = 20
    MAX_OUTPUT_TOKENS_PER_CALL: int = 2000
    MAX_OUTPUT_TOKENS_PER_TURN: int = 12000
    WRAP_UP_MAX_TOKENS: int = 300
    GRAPH_RECURSION_LIMIT: int = 80
    MODEL_PRICES_USD_PER_MILLION: dict[str, tuple[float, float]] = {
        "gpt-4o-mini": (0.15, 0.60),
        "gpt-5.4-mini": (0.75, 4.50),
        "gpt-5.6-luna": (0.20, 1.20),
        }

    TAVILY_API_KEY: SecretStr | None = None
    REDIS_WEB_SEARCH_PREFIX: str = "ai-native-fpa:websearch"
    WEB_SEARCH_DEPTH: str = "basic"
    WEB_SEARCH_MAX_RESULTS: int = 5
    WEB_SEARCH_COUNTRY: str = "india"
    WEB_SEARCH_CONTENT_CHARS: int = 1500
    WEB_SEARCH_TIMEOUT_SECONDS: float = 6
    WEB_SEARCH_WAIT_SECONDS: float = 3
    WEB_SEARCH_LOCK_SECONDS: int = 10
    WEB_SEARCH_TTL_SECONDS: dict[str, int] = {
        "live": 30 * 60,
        "today": 24 * 60 * 60,
        "recent": 7 * 24 * 60 * 60,
        "evergreen": 10 * 24 * 60 * 60,
        }

    WEB_PREVIEW_TIMEOUT_SECONDS: float = 2
    WEB_PREVIEW_MAX_BYTES: int = 200_000

    YAHOO_CHART_URL: str = "https://query1.finance.yahoo.com/v8/finance/chart"
    REDIS_INDEX_QUOTE_PREFIX: str = "ai-native-fpa:indexquote"
    INDEX_QUOTE_OPEN_TTL_SECONDS: int = 60
    INDEX_QUOTE_TIMEOUT_SECONDS: float = 5

    TRANSCRIBE_MODEL: str = "gpt-4o-mini-transcribe"
    TRANSCRIBE_TIMEOUT_SECONDS: float = 20
    MAX_AUDIO_BYTES: int = 4 * 1024 * 1024

    UPLOAD_DIR: str = "var/uploads"
    S3_BUCKET: str | None = None
    S3_REGION: str = "ap-southeast-2"
    MAX_DOCUMENT_BYTES: int = 10 * 1024 * 1024
    MAPPING_MODEL: str | None = None
    PAGE_MODEL: str | None = None
    MAPPING_SAMPLE_ROWS: int = 3

    KNOWLEDGE_MODEL: str = "gpt-4o-mini"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_BATCH_SIZE: int = 64
    KNOWLEDGE_DESCRIBE_CHARS: int = 24000
    KNOWLEDGE_CANDIDATES: int = 20
    KNOWLEDGE_RESULTS: int = 5
    KNOWLEDGE_MAX_DISTANCE: float = 0.7
    KNOWLEDGE_RRF_K: int = 60
    KNOWLEDGE_EF_SEARCH: int = 100
    REDIS_DOCUMENT_STREAM: str = "ai-native-fpa:documents"
    REDIS_DOCUMENT_CONSUMER_GROUP: str = "document-workers"
    DOCUMENT_WORKER_BATCH_SIZE: int = 2
    DOCUMENT_WORKER_RETRY_LIMIT: int = 3
    DOCUMENT_WORKER_CLAIM_AFTER_SECONDS: int = 600

    DEMO_MAX_MESSAGES: int = 20
    DEMO_MAX_PER_IP_PER_HOUR: int = 5
    DEMO_MAX_PER_DAY: int = 50
    DEMO_KEEP_DAYS: int = 7
    DEMO_CLEANUP_INTERVAL_SECONDS: float = 3600
    DEMO_CLEANUP_BATCH_SIZE: int = 20
    REDIS_DEMO_PREFIX: str = "ai-native-fpa:demo"

    LANGFUSE_PUBLIC_KEY: str | None = None
    LANGFUSE_SECRET_KEY: SecretStr | None = None
    LANGFUSE_BASE_URL: str = "https://cloud.langfuse.com"


@lru_cache
def get_settings() -> Settings:

    """Build the settings once and reuse them for every caller."""

    return Settings()
