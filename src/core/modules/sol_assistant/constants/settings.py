"""System parameter keys of the assistant's settings and their defaults."""

MODEL_PARAMETER = "sol_assistant.model"
DEFAULT_MODEL = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
UNDERSTAND_MODEL_PARAMETER = "sol_assistant.understand_model"
VERIFY_MODEL_PARAMETER = "sol_assistant.verify_model"
DEFAULT_STAGE_MODEL = "global.amazon.nova-2-lite-v1:0"
PERSON_LIMIT_PARAMETER = "sol_assistant.daily_tokens_per_person"
DEFAULT_PERSON_LIMIT = 5_000_000
LABORATORY_LIMIT_PARAMETER = "sol_assistant.daily_tokens_laboratory"
DEFAULT_LABORATORY_LIMIT = 100_000_000
RETENTION_PARAMETER = "sol_assistant.retention_days"
DEFAULT_RETENTION_DAYS = 90
