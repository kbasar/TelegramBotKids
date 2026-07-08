# AI Kids Content Factory

A lightweight project scaffold for an AI-driven Telegram video production pipeline.

## Features

- Excel/CSV-driven content workflow
- ElevenLabs audio synthesis
- OpenAI image generation support
- Google Gemini / Imagen integration stub
- Telegram distribution with fallback upload logic

## Setup

1. Create a virtual environment and activate it.
2. Install runtime dependencies:

```bash
pip install -r requirements.txt
```

3. Install developer dependencies:

```bash
pip install -r dev-requirements.txt
```

4. Copy `.env.example` to `.env` and fill in your API keys.

5. Run the content factory:

```bash
python run_factory.py
```

## Example `.env`

```text
OPENAI_API_KEY=your-openai-api-key
GEMINI_API_KEY=your-gemini-api-key
ELEVENLABS_API_KEY=your-elevenlabs-api-key
TELEGRAM_BOT_TOKEN=your-telegram-bot-token
```

## Development

Install the developer toolchain:

```bash
pip install -r dev-requirements.txt
```

Install the Git hook:

```bash
pre-commit install
```

Run the full pre-commit suite:

```bash
pre-commit run --all-files
```

Run unit tests:

```bash
python -m unittest discover -s tests -p 'test_*.py'
```

## Packaging

Build source and wheel distributions:

```bash
python -m build --sdist --wheel
```

The built artifacts will appear under `dist/`.

## Documentation

Additional architecture and usage details are available in the `docs/` directory.
# TelegramBotKids
