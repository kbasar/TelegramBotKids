# AI Kids Agent Architecture

## Overview

The agent is built around a content pipeline that reads rows from a CSV-driven matrix and generates content for approved records.

The pipeline includes:

- audio generation via ElevenLabs
- image generation via OpenAI (DALL·E 3) or Google Imagen stub
- video assembly via a local or stub video provider
- distribution via Telegram with fallback streaming support

## Package structure

- `ai_kids_bot/factory.py` — core agent implementation and orchestration
- `run_factory.py` — entrypoint script for local execution
- `tests/test_factory.py` — unit tests for core pipeline behavior
- `.pre-commit-config.yaml` — pre-commit hooks for formatting and linting
- `.github/workflows/ci.yml` — CI workflow for linting, tests, and package build

## Agent loop

1. Load CSV matrix rows.
2. Filter rows marked `approved`.
3. Generate narration audio.
4. Generate image assets.
5. Generate or retrieve video URL.
6. Stitch audio and video or fallback to direct upload.
7. Update row status to `Posted` and save CSV backup.
