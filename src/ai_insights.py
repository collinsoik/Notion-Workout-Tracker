"""
AI-powered workout insights using DeepSeek API.
Provides intelligent analysis of training patterns and personalized recommendations.
"""

from typing import Optional
from openai import OpenAI

from . import config
from .notion_client import ExerciseEntry


class AIInsights:
    """Generate AI-powered insights for workout progression."""

    def __init__(self):
        if not config.DEEPSEEK_API_KEY:
            raise ValueError("DEEPSEEK_API_KEY not set")

        self.client = OpenAI(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.DEEPSEEK_BASE_URL
        )
        self.model = config.DEEPSEEK_MODEL

    def analyze_exercise_progression(
        self,
        movement: str,
        history: list[ExerciseEntry],
        current_suggestion: float
    ) -> dict:
        """
        Get AI analysis of exercise progression and personalized advice.

        Returns:
            dict with keys: suggested_weight, confidence, reasoning, tips
        """
        if not history:
            return {
                "suggested_weight": current_suggestion,
                "confidence": "low",
                "reasoning": "No history available for AI analysis",
                "tips": None
            }

        # Build history summary for AI
        history_text = self._format_history(history)

        prompt = f"""Analyze this workout data and suggest the next weight.

Exercise: {movement}
History (recent first):
{history_text}

Algorithm suggestion: {current_suggestion} lbs

Rules:
- Increase weight only if hit all target reps for 2+ sessions at same weight
- Keep same weight if missed reps
- Consider progressive overload

Return ONLY JSON: {{"weight": NUMBER, "confidence": "high/medium/low"}}"""

        try:
            # Reasoner model doesn't support temperature
            if "reasoner" in self.model:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=1000
                )
            else:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3,
                    max_tokens=300
                )

            choice = response.choices[0]
            result_text = choice.message.content.strip()

            # Log full reasoning if available (from reasoner model)
            if hasattr(choice.message, 'reasoning_content') and choice.message.reasoning_content:
                from . import logger as log
                log.logger.debug(f"  AI Reasoning:\n{choice.message.reasoning_content}")

            # Parse JSON response
            import json
            # Handle potential markdown code blocks
            if "```" in result_text:
                result_text = result_text.split("```")[1]
                if result_text.startswith("json"):
                    result_text = result_text[4:]

            result = json.loads(result_text)

            return {
                "suggested_weight": float(result.get("weight", current_suggestion)),
                "confidence": result.get("confidence", "medium")
            }

        except Exception as e:
            print(f"AI analysis error: {e}")
            return {
                "suggested_weight": current_suggestion,
                "confidence": "low"
            }

    def get_workout_summary(self, exercises: list[ExerciseEntry]) -> str:
        """
        Generate an AI summary of a completed workout.
        """
        if not exercises:
            return "No exercises to analyze."

        workout_text = "\n".join([
            f"- {e.movement}: {e.weight} lbs, reps={e.reps}, target={e.sets_target}"
            for e in exercises if e.weight
        ])

        prompt = f"""Analyze this workout and give a brief summary (2-3 sentences):

{workout_text}

Focus on: overall performance, any exercises where reps dropped, and one suggestion for next session."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
                max_tokens=150
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            return f"Summary unavailable: {e}"

    def detect_plateau(self, movement: str, history: list[ExerciseEntry]) -> Optional[str]:
        """
        Detect if an exercise has plateaued and suggest solutions.
        """
        if len(history) < 4:
            return None

        # Check if weight has been the same for 4+ sessions
        weights = [h.weight for h in history[:4]]
        if len(set(weights)) == 1:
            prompt = f"""The exercise "{movement}" has been stuck at {weights[0]} lbs for 4+ sessions.

Suggest ONE specific technique to break through this plateau (1-2 sentences).
Options: deload week, rep scheme change, variation swap, tempo change, etc."""

            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.7,
                    max_tokens=100
                )
                return response.choices[0].message.content.strip()
            except:
                return "Consider a deload week or changing rep ranges to break through."

        return None

    def _format_history(self, history: list[ExerciseEntry]) -> str:
        """Format exercise history for AI prompt."""
        lines = []
        for i, entry in enumerate(history[:5]):  # Last 5 sessions
            reps_str = ",".join(str(r) for r in entry.reps) if entry.reps else "?"
            lines.append(
                f"{i+1}. {entry.workout_date}: {entry.weight} lbs, "
                f"reps per set: [{reps_str}], target: {entry.sets_target}"
            )
        return "\n".join(lines)


def get_ai_insights() -> Optional[AIInsights]:
    """Get AI insights instance if configured."""
    if config.DEEPSEEK_API_KEY:
        try:
            return AIInsights()
        except Exception as e:
            print(f"Could not initialize AI insights: {e}")
    return None
