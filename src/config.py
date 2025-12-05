import os
import json
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Notion API settings
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
DATABASE_ID = os.getenv("DATABASE_ID")

# Property names (with defaults matching your setup)
WORKOUT_TYPE_PROPERTY = os.getenv("WORKOUT_TYPE_PROPERTY", "Workout Type")
MOVEMENT_PROPERTY = os.getenv("MOVEMENT_PROPERTY", "Movement")
REPS_PROPERTY = os.getenv("REPS_PROPERTY", "Reps")
WEIGHT_PROPERTY = os.getenv("WEIGHT_PROPERTY", "Weight")
SETS_PROPERTY = os.getenv("SETS_PROPERTY", "Sets")
SUGGESTION_REASON_PROPERTY = os.getenv("SUGGESTION_REASON_PROPERTY", "Suggestion Reason")

# Polling interval
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "60"))

# DeepSeek AI settings
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# Load exercise configuration
def load_exercise_config() -> dict:
    """Load exercise-specific weight increments from JSON file."""
    config_path = Path(__file__).parent.parent / "exercise_config.json"
    if config_path.exists():
        with open(config_path, "r") as f:
            return json.load(f)
    return {
        "default_increment": 5,
        "exercises": {},
        "progression_settings": {
            "consecutive_sessions_to_increase": 2,
            "stagnation_threshold_sessions": 4,
            "history_lookback_sessions": 5
        }
    }

EXERCISE_CONFIG = load_exercise_config()

def get_weight_increment(exercise_name: str) -> float:
    """Get the weight increment for a specific exercise."""
    exercises = EXERCISE_CONFIG.get("exercises", {})
    default = EXERCISE_CONFIG.get("default_increment", 2.5)

    # Try exact match first
    if exercise_name in exercises:
        value = exercises[exercise_name]
        # If null/None, use default
        return value if value is not None else default

    # Try case-insensitive match
    for name, increment in exercises.items():
        # Skip comment keys
        if name.startswith("_"):
            continue
        if name.lower() == exercise_name.lower():
            return increment if increment is not None else default

    # Return default
    return default

def get_progression_settings() -> dict:
    """Get progression algorithm settings."""
    return EXERCISE_CONFIG.get("progression_settings", {
        "consecutive_sessions_to_increase": 2,
        "stagnation_threshold_sessions": 4,
        "history_lookback_sessions": 5
    })
