from datetime import datetime, date
from typing import Optional
from dataclasses import dataclass
import httpx
from notion_client import Client

from . import config


@dataclass
class ExerciseEntry:
    """Represents a single exercise entry from a workout table row."""
    row_id: str  # The table row block ID
    table_id: str  # The parent table block ID
    position_label: str  # e.g., "Main Lift", "Superset 1 - A1"
    movement: str  # The actual exercise name
    reps: Optional[list[int]]  # List of reps per set
    weight: Optional[float]
    sets_target: Optional[str]  # e.g., "4x6-8"
    workout_date: date
    workout_type: Optional[str]


class NotionWorkoutClient:
    """Client for interacting with Notion workout database using table blocks."""

    NOTION_VERSION = "2022-06-28"
    BASE_URL = "https://api.notion.com/v1"

    # Column indices in your table
    COL_MOVEMENT = 0
    COL_REPS = 1
    COL_WEIGHT = 2
    COL_SETS = 3

    def __init__(self):
        if not config.NOTION_API_KEY:
            raise ValueError("NOTION_API_KEY not set in environment")
        if not config.DATABASE_ID:
            raise ValueError("DATABASE_ID not set in environment")

        self.client = Client(auth=config.NOTION_API_KEY)
        self.api_key = config.NOTION_API_KEY
        self.database_id = self._format_id(config.DATABASE_ID)

        self._http_client = httpx.Client(
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Notion-Version": self.NOTION_VERSION,
                "Content-Type": "application/json"
            },
            timeout=30.0
        )

    def _format_id(self, raw_id: str) -> str:
        """Format a Notion ID with hyphens if needed."""
        if "-" in raw_id:
            return raw_id
        return f"{raw_id[:8]}-{raw_id[8:12]}-{raw_id[12:16]}-{raw_id[16:20]}-{raw_id[20:]}"

    def _query_database(self, database_id: str, filter_params: Optional[dict] = None) -> dict:
        """Query a database using direct HTTP call."""
        url = f"{self.BASE_URL}/databases/{database_id}/query"
        body = filter_params or {}
        response = self._http_client.post(url, json=body)
        response.raise_for_status()
        return response.json()

    def get_workout_pages(self, created_after: Optional[date] = None) -> list[dict]:
        """Fetch workout pages from the parent database."""
        filter_params = {
            "sorts": [{"timestamp": "created_time", "direction": "descending"}]
        }

        if created_after:
            filter_params["filter"] = {
                "timestamp": "created_time",
                "created_time": {
                    "on_or_after": created_after.isoformat()
                }
            }

        response = self._query_database(self.database_id, filter_params)
        return response.get("results", [])

    def get_table_block_id(self, page_id: str) -> Optional[str]:
        """Find the table block within a workout page."""
        blocks = self.client.blocks.children.list(block_id=page_id)

        for block in blocks.get("results", []):
            if block.get("type") == "table":
                return block.get("id")

        return None

    def get_table_rows(self, table_id: str) -> list[dict]:
        """Get all rows from a table block."""
        rows = self.client.blocks.children.list(block_id=table_id)
        return [r for r in rows.get("results", []) if r.get("type") == "table_row"]

    def parse_table_row(
        self,
        row: dict,
        table_id: str,
        workout_date: date,
        workout_type: Optional[str] = None
    ) -> Optional[ExerciseEntry]:
        """Parse a table row into an ExerciseEntry."""
        cells = row.get("table_row", {}).get("cells", [])

        if len(cells) < 4:
            return None

        # Parse Movement column (has bold label + exercise name)
        movement_cell = cells[self.COL_MOVEMENT]
        position_label = ""
        exercise_name = ""

        for text_obj in movement_cell:
            plain_text = text_obj.get("plain_text", "").strip()
            annotations = text_obj.get("annotations", {})

            if annotations.get("bold"):
                position_label = plain_text
            else:
                # Remove leading newline
                exercise_name = plain_text.lstrip("\n").strip()

        # Skip header row or rows without exercise names
        if position_label == "Movement" or position_label == "" or not exercise_name:
            return None

        # Parse Reps column (newline-separated values)
        reps_cell = cells[self.COL_REPS]
        reps_text = "".join(t.get("plain_text", "") for t in reps_cell)
        reps_list = []
        for rep_str in reps_text.split("\n"):
            rep_str = rep_str.strip()
            # Handle notes in parentheses like "10(22.5)"
            if "(" in rep_str:
                rep_str = rep_str.split("(")[0]
            try:
                reps_list.append(int(rep_str))
            except ValueError:
                pass

        # Parse Weight column
        weight_cell = cells[self.COL_WEIGHT]
        weight_text = "".join(t.get("plain_text", "") for t in weight_cell).strip()
        weight = None
        if weight_text:
            try:
                weight = float(weight_text)
            except ValueError:
                pass

        # Parse Sets column
        sets_cell = cells[self.COL_SETS]
        sets_target = "".join(t.get("plain_text", "") for t in sets_cell).strip()

        return ExerciseEntry(
            row_id=row.get("id"),
            table_id=table_id,
            position_label=position_label,
            movement=exercise_name,
            reps=reps_list if reps_list else None,
            weight=weight,
            sets_target=sets_target,
            workout_date=workout_date,
            workout_type=workout_type
        )

    def get_exercises_for_workout(self, page_id: str, workout_date: date, workout_type: Optional[str] = None) -> list[ExerciseEntry]:
        """Get all exercise entries from a workout page's table."""
        table_id = self.get_table_block_id(page_id)
        if not table_id:
            return []

        exercises = []
        rows = self.get_table_rows(table_id)

        for row in rows:
            entry = self.parse_table_row(row, table_id, workout_date, workout_type)
            if entry:
                exercises.append(entry)

        return exercises

    def get_workout_type(self, page: dict) -> Optional[str]:
        """Extract the workout type from a page's properties."""
        props = page.get("properties", {})
        type_prop = props.get(config.WORKOUT_TYPE_PROPERTY, {})

        if type_prop.get("type") == "select":
            select = type_prop.get("select")
            if select:
                return select.get("name")
        return None

    def get_workout_date(self, page: dict) -> date:
        """Extract the date from a page's Date property or created_time."""
        props = page.get("properties", {})

        # Try Date property first
        date_prop = props.get("Date", {})
        if date_prop.get("type") == "date":
            date_val = date_prop.get("date")
            if date_val and date_val.get("start"):
                return datetime.fromisoformat(date_val["start"]).date()

        # Fall back to created_time
        created_time = page.get("created_time", "")
        if created_time:
            return datetime.fromisoformat(created_time.replace("Z", "+00:00")).date()

        return date.today()

    def get_exercise_history(self, movement: str, limit: int = 10) -> list[ExerciseEntry]:
        """
        Get the history of a specific exercise across all workouts.
        Returns entries sorted by date (most recent first).
        """
        history = []
        movement_lower = movement.lower()

        # Get all workout pages
        pages = self.get_workout_pages()

        for page in pages:
            page_id = page.get("id")
            workout_date = self.get_workout_date(page)
            workout_type = self.get_workout_type(page)

            # Get exercises for this workout
            exercises = self.get_exercises_for_workout(page_id, workout_date, workout_type)

            for entry in exercises:
                # Match by exercise name (flexible matching)
                if self._movements_match(entry.movement, movement):
                    # Only include entries that have weight data (completed workouts)
                    if entry.weight is not None:
                        history.append(entry)

            if len(history) >= limit:
                break

        return history[:limit]

    def _movements_match(self, movement1: str, movement2: str) -> bool:
        """Check if two movement names match (flexible matching)."""
        m1 = movement1.lower().strip()
        m2 = movement2.lower().strip()

        # Exact match
        if m1 == m2:
            return True

        # Handle "or" alternatives (e.g., "Incline DB Press or Cable Press")
        for part in m1.split(" or "):
            if part.strip() == m2:
                return True

        for part in m2.split(" or "):
            if part.strip() == m1:
                return True

        # Check if one contains the other
        return m1 in m2 or m2 in m1

    def has_unfilled_weights(self, page_id: str) -> bool:
        """Check if a workout page has exercises without weights filled in."""
        workout_date = date.today()  # Just for parsing
        exercises = self.get_exercises_for_workout(page_id, workout_date)

        for entry in exercises:
            if entry.movement and entry.weight is None:
                return True

        return False

    def update_table_row_weight(
        self,
        row_id: str,
        suggested_weight: float,
        current_cells: list,
        reason: Optional[str] = None
    ) -> bool:
        """Update a table row with suggested weight."""
        # Build new cells - keep existing content, update weight column
        new_cells = []

        for i, cell in enumerate(current_cells):
            if i == self.COL_WEIGHT:
                # Update weight column with suggested weight
                new_cells.append([{
                    "type": "text",
                    "text": {"content": str(suggested_weight)},
                    "plain_text": str(suggested_weight)
                }])
            else:
                # Keep existing content
                new_cells.append(cell)

        try:
            self.client.blocks.update(
                block_id=row_id,
                table_row={"cells": new_cells}
            )
            return True
        except Exception as e:
            print(f"Error updating row {row_id}: {e}")
            return False

    def get_unfilled_exercises(self, page_id: str, workout_date: date, workout_type: Optional[str] = None) -> list[ExerciseEntry]:
        """Get exercises that need weight suggestions."""
        exercises = self.get_exercises_for_workout(page_id, workout_date, workout_type)
        return [e for e in exercises if e.movement and e.weight is None]

    def get_row_cells(self, row_id: str) -> list:
        """Get the current cells of a table row."""
        try:
            block = self.client.blocks.retrieve(block_id=row_id)
            return block.get("table_row", {}).get("cells", [])
        except Exception as e:
            print(f"Error retrieving row {row_id}: {e}")
            return []
