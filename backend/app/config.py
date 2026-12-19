"""Central settings, read from environment variables (see .env.example)."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock")  # "mock" | "gemini"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]
CHUNK_MAX_CHARS = int(os.getenv("CHUNK_MAX_CHARS", "700"))
KEYWORDS_PER_CONCEPT = int(os.getenv("KEYWORDS_PER_CONCEPT", "6"))
CALIBRATION_PRIOR_WEIGHT = float(os.getenv("CALIBRATION_PRIOR_WEIGHT", "3"))
MAX_QUESTIONS_PER_OBJECTIVE = int(
    os.getenv("MAX_QUESTIONS_PER_OBJECTIVE", os.getenv("MAX_QUESTIONS_PER_CONCEPT", "4"))
)
