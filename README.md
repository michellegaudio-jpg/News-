# News Digest Generator

This repository includes a Python script that pulls **top daily global news stories** from reputable sources, groups them by topic, adds source attribution, and generates short summaries plus critical-impact notes.

It also includes a dedicated **Canada subsection**.

## Run

```bash
python3 news_digest.py --max-stories 20 --canada-stories 8 --format markdown --output daily_news.md
```

## Options

- `--max-stories` (default `20`): Number of global stories.
- `--canada-stories` (default `8`): Number of Canada stories.
- `--format` (`markdown` or `json`, default `markdown`).
- `--output`: Optional file path. If omitted, prints to stdout.

## Notes

- Source collection uses Google News RSS topic feeds.
- Stories are filtered through a curated list of reputable global outlets.
- Summaries and critical impact text are concise and heuristic.
