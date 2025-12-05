# Notion Workout Tracker

Automatically suggests weights for your Notion workout pages based on your training history and progressive overload principles.

## Features

- **Auto-fill weights**: Polls your Notion workout database and fills in suggested weights
- **Progressive overload**: Only suggests increases after 2+ successful sessions
- **AI-powered analysis**: Uses DeepSeek AI to analyze your training patterns
- **Detailed logging**: All actions logged to `logs/` folder

## Setup

### 1. Install dependencies

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your credentials
```

Required:
- `NOTION_API_KEY` - Your Notion integration token
- `DATABASE_ID` - Your workout database ID

Optional:
- `DEEPSEEK_API_KEY` - For AI-powered suggestions
- `DEEPSEEK_MODEL` - `deepseek-reasoner` (thinking) or `deepseek-chat` (fast)

### 3. Configure exercise increments

Edit `exercise_config.json` to set weight increments for each exercise based on your gym's equipment.

### 4. Run the service

```bash
python -m src.main
```

The service will check every 60 seconds for new workouts needing weight suggestions.

## How It Works

1. You create a new workout page from your template
2. The script detects the new page (within 60 seconds)
3. For each exercise without a weight:
   - Looks up your history for that movement
   - Calculates suggested weight based on progressive overload
   - Optionally enhances with AI analysis
4. Fills in the Weight column automatically

## Progression Rules

| Condition | Action |
|-----------|--------|
| Hit target reps for 2+ sessions | Increase weight |
| Only 1 successful session | Keep same weight |
| Missed reps on any set | Keep same weight |
| Stagnant 4+ sessions | Flag for review |
| No history | Leave blank |

## Project Structure

```
notion-workout-tracker/
├── src/
│   ├── main.py           # Service entry point
│   ├── notion_client.py  # Notion API interactions
│   ├── progression.py    # Weight suggestion algorithm
│   ├── ai_insights.py    # DeepSeek AI integration
│   ├── config.py         # Configuration loader
│   └── logger.py         # Logging setup
├── logs/                 # Daily log files
├── exercise_config.json  # Exercise weight increments
├── .env                  # Your credentials (not in git)
└── requirements.txt
```

## Notion Setup

Your Notion database should have:
- Parent database with workout pages (with "Workout Type" property)
- Each workout page contains a table with columns:
  - Movement (with exercise name)
  - Reps
  - Weight
  - Sets

The integration needs to be connected to your database in Notion settings.
