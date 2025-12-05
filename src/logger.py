"""
Logging configuration for the workout tracker.
Logs all activity to both console and a log file.
"""

import logging
import os
from datetime import datetime
from pathlib import Path


def setup_logger(name: str = "workout_tracker") -> logging.Logger:
    """
    Set up a logger that writes to both console and file.

    Log file is created in the project root directory with timestamp.
    """
    # Get project root (parent of src/)
    project_root = Path(__file__).parent.parent
    logs_dir = project_root / "logs"
    logs_dir.mkdir(exist_ok=True)

    # Create log filename with date
    log_filename = f"workout_tracker_{datetime.now().strftime('%Y-%m-%d')}.log"
    log_path = logs_dir / log_filename

    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    # Prevent duplicate handlers if called multiple times
    if logger.handlers:
        return logger

    # File handler - detailed logging
    file_handler = logging.FileHandler(log_path, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_format = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_format)

    # Console handler - less verbose
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter('%(message)s')
    console_handler.setFormatter(console_format)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


# Global logger instance
logger = setup_logger()


def log_startup(config_info: dict):
    """Log service startup with configuration details."""
    logger.info("=" * 60)
    logger.info("WORKOUT SUGGESTION SERVICE STARTED")
    logger.info("=" * 60)
    for key, value in config_info.items():
        logger.info(f"  {key}: {value}")
    logger.info("-" * 60)


def log_workout_check(num_pages: int):
    """Log when checking for workouts."""
    logger.debug(f"Checking for workouts needing suggestions...")
    logger.debug(f"Found {num_pages} recent workout pages to check")


def log_page_skip(page_id: str, reason: str):
    """Log when skipping a page."""
    logger.debug(f"Skipping page {page_id[:8]}... - {reason}")


def log_workout_processing(workout_type: str, workout_date, num_exercises: int):
    """Log when starting to process a workout."""
    logger.info(f"\nProcessing: {workout_type} ({workout_date})")
    logger.debug(f"  Found {num_exercises} exercises needing suggestions")


def log_exercise_history(movement: str, history_count: int, history_details: list):
    """Log exercise history lookup."""
    logger.debug(f"  Looking up history for: {movement}")
    logger.debug(f"    Found {history_count} previous entries")
    for h in history_details[:3]:  # Log last 3
        logger.debug(f"      {h['date']}: {h['weight']} lbs, reps={h['reps']}")


def log_suggestion(position: str, movement: str, suggested_weight: float, reason: str, source: str = "algorithm"):
    """Log a weight suggestion."""
    logger.info(f"  [{position}] {movement}")
    logger.info(f"    Suggested: {suggested_weight} lbs ({source})")
    logger.info(f"    Reason: {reason}")


def log_suggestion_skip(position: str, movement: str, reason: str):
    """Log when skipping a suggestion."""
    logger.info(f"  [{position}] {movement}")
    logger.info(f"    Skipped: {reason}")


def log_update_success(movement: str, weight: float):
    """Log successful Notion update."""
    logger.debug(f"    Successfully updated {movement} to {weight} lbs in Notion")


def log_update_failure(movement: str, error: str):
    """Log failed Notion update."""
    logger.error(f"    FAILED to update {movement}: {error}")


def log_ai_analysis(movement: str, ai_suggestion: float, confidence: str, reasoning: str):
    """Log AI analysis results."""
    logger.debug(f"  AI Analysis for {movement}:")
    logger.debug(f"    AI Suggested: {ai_suggestion} lbs (confidence: {confidence})")
    logger.debug(f"    AI Reasoning: {reasoning}")


def log_summary(updated_count: int, skipped_count: int):
    """Log processing summary."""
    logger.info("-" * 40)
    logger.info(f"Summary: {updated_count} updated, {skipped_count} skipped")
    logger.info("-" * 40)


def log_error(error: str, exc_info: bool = False):
    """Log an error."""
    logger.error(f"ERROR: {error}", exc_info=exc_info)


def log_shutdown():
    """Log service shutdown."""
    logger.info("\nService stopped.")
    logger.info("=" * 60)
