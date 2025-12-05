#!/usr/bin/env python3
"""
Notion Workout Weight Suggestion Service

Polls your Notion workout database and auto-populates suggested weights
based on your exercise history and progressive overload principles.
"""

import time
import schedule
from datetime import date

from . import config
from .notion_client import NotionWorkoutClient, ExerciseEntry
from .progression import calculate_suggested_weight, SuggestionResult
from .ai_insights import get_ai_insights, AIInsights
from . import logger as log


class WorkoutSuggestionService:
    """Service that monitors Notion and populates weight suggestions."""

    def __init__(self):
        self.client = NotionWorkoutClient()
        self.processed_pages: set[str] = set()
        self.ai = get_ai_insights()

        # Log startup configuration
        log.log_startup({
            "Database ID": f"{config.DATABASE_ID[:8]}...",
            "Poll Interval": f"{config.POLL_INTERVAL} seconds",
            "AI Insights": "Enabled (DeepSeek)" if self.ai else "Disabled",
            "Log File": f"logs/workout_tracker_{date.today()}.log"
        })

    def process_workout_page(self, page: dict) -> tuple[int, int]:
        """
        Process a single workout page, adding weight suggestions.
        Returns (updated_count, skipped_count).
        """
        page_id = page.get("id")
        workout_date = self.client.get_workout_date(page)
        workout_type = self.client.get_workout_type(page)

        # Get exercises without weights
        unfilled = self.client.get_unfilled_exercises(page_id, workout_date, workout_type)

        if not unfilled:
            log.log_page_skip(page_id, "no unfilled exercises")
            return 0, 0

        log.log_workout_processing(workout_type or "Unknown", workout_date, len(unfilled))

        updated_count = 0
        skipped_count = 0

        for exercise in unfilled:
            suggestion, source = self._get_suggestion_for_exercise(exercise)

            if suggestion.should_update and suggestion.suggested_weight is not None:
                # Get current cells to preserve other data
                current_cells = self.client.get_row_cells(exercise.row_id)

                if current_cells:
                    success = self.client.update_table_row_weight(
                        exercise.row_id,
                        suggestion.suggested_weight,
                        current_cells,
                        suggestion.reason
                    )
                    if success:
                        log.log_suggestion(
                            exercise.position_label,
                            exercise.movement,
                            suggestion.suggested_weight,
                            suggestion.reason,
                            source
                        )
                        log.log_update_success(exercise.movement, suggestion.suggested_weight)
                        updated_count += 1
                    else:
                        log.log_update_failure(exercise.movement, "Notion API error")
                        skipped_count += 1
            else:
                log.log_suggestion_skip(
                    exercise.position_label,
                    exercise.movement,
                    "No history available"
                )
                skipped_count += 1

        return updated_count, skipped_count

    def _get_suggestion_for_exercise(self, exercise: ExerciseEntry) -> tuple[SuggestionResult, str]:
        """
        Get weight suggestion for an exercise, optionally enhanced with AI.
        Returns (suggestion, source) where source is 'algorithm' or 'AI'.
        """
        settings = config.get_progression_settings()
        lookback = settings.get("history_lookback_sessions", 5)

        # Get exercise history
        history = self.client.get_exercise_history(exercise.movement, limit=lookback)

        # Log history lookup
        history_details = [
            {"date": str(h.workout_date), "weight": h.weight, "reps": h.reps}
            for h in history
        ]
        log.log_exercise_history(exercise.movement, len(history), history_details)

        # Calculate base suggestion using algorithm
        base_suggestion = calculate_suggested_weight(exercise.movement, history)

        # Enhance with AI if available and we have history
        if self.ai and history and base_suggestion.should_update:
            ai_result = self.ai.analyze_exercise_progression(
                exercise.movement,
                history,
                base_suggestion.suggested_weight
            )

            log.log_ai_analysis(
                exercise.movement,
                ai_result["suggested_weight"],
                ai_result["confidence"],
                f"AI suggested {ai_result['suggested_weight']} lbs"
            )

            # Use AI suggestion if confident
            if ai_result["confidence"] in ["high", "medium"]:
                # Generate simple reason based on AI decision
                if ai_result["suggested_weight"] > base_suggestion.suggested_weight:
                    reason = f"AI: Ready to increase to {ai_result['suggested_weight']} lbs"
                elif ai_result["suggested_weight"] < base_suggestion.suggested_weight:
                    reason = f"AI: Recommends lowering to {ai_result['suggested_weight']} lbs"
                else:
                    reason = f"AI: Stay at {ai_result['suggested_weight']} lbs"

                return SuggestionResult(
                    suggested_weight=ai_result["suggested_weight"],
                    confidence=base_suggestion.confidence,
                    reason=reason,
                    should_update=True
                ), "AI"

            # Check for plateau warnings
            plateau_advice = self.ai.detect_plateau(exercise.movement, history)
            if plateau_advice:
                log.logger.debug(f"  Plateau detected for {exercise.movement}: {plateau_advice}")
                return SuggestionResult(
                    suggested_weight=base_suggestion.suggested_weight,
                    confidence=base_suggestion.confidence,
                    reason=f"{base_suggestion.reason} | Plateau: {plateau_advice}",
                    should_update=True
                ), "algorithm+plateau"

        return base_suggestion, "algorithm"

    def check_for_new_workouts(self):
        """Check for workout pages that need suggestions."""
        log.logger.info(f"\n[{date.today()}] Checking for workouts...")

        # Get recent workouts (last 10 to be safe)
        pages = self.client.get_workout_pages()[:10]
        log.log_workout_check(len(pages))

        total_updated = 0
        total_skipped = 0

        for page in pages:
            page_id = page.get("id")

            # Skip if already processed in this session
            if page_id in self.processed_pages:
                log.log_page_skip(page_id, "already processed this session")
                continue

            # Check if it has unfilled weights
            if self.client.has_unfilled_weights(page_id):
                updated, skipped = self.process_workout_page(page)
                total_updated += updated
                total_skipped += skipped

                # Mark as processed if we updated something
                if updated > 0:
                    self.processed_pages.add(page_id)
            else:
                log.log_page_skip(page_id, "all weights filled")

        log.log_summary(total_updated, total_skipped)

    def run_once(self):
        """Run a single check (useful for manual triggering)."""
        self.check_for_new_workouts()

    def run(self):
        """Start the polling service."""
        log.logger.info(f"\nPolling every {config.POLL_INTERVAL} seconds. Press Ctrl+C to stop.\n")

        # Run immediately on start
        self.check_for_new_workouts()

        # Schedule periodic checks
        schedule.every(config.POLL_INTERVAL).seconds.do(self.check_for_new_workouts)

        try:
            while True:
                schedule.run_pending()
                time.sleep(1)
        except KeyboardInterrupt:
            log.log_shutdown()


def main():
    """Entry point for the service."""
    try:
        service = WorkoutSuggestionService()
        service.run()
    except ValueError as e:
        log.log_error(f"Configuration error: {e}")
        print("\nPlease ensure your .env file contains:")
        print("  NOTION_API_KEY=your_api_key")
        print("  DATABASE_ID=your_database_id")
        return 1
    except Exception as e:
        log.log_error(str(e), exc_info=True)
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
