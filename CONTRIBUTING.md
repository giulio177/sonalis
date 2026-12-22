# Contributing to Sonalis

Thanks for your interest in contributing to Sonalis.

## Ways to help

- **Report bugs** using the [Bug report](https://github.com/giulio177/sonalis/issues/new?template=bug_report.yml) template, including your Sonalis version, environment, and relevant container logs (with any secrets or personal URLs removed).
- **Suggest features** using the [Feature request](https://github.com/giulio177/sonalis/issues/new?template=feature_request.yml) template.
- **Improve translations**: web UI strings live in `backend/app/static/locales/` (`en.json` is the source, synced with Crowdin).
- **Submit pull requests** for bug fixes, tests, documentation, or agreed features. For larger changes, open an issue first so we can align on the approach.

## Local development setup

Requirements: Python 3.12+, `ffmpeg`, and a reachable Jellyfin instance (optional for unit tests).

```sh
python3 -m venv backend/venv
backend/venv/bin/pip install -r backend/requirements.txt pytest
```

### Verification before opening a PR

```sh
# Syntax check
backend/venv/bin/python3 -m py_compile backend/app/main.py backend/app/config.py backend/app/models/*.py backend/app/services/*.py

# Automated test suite
backend/venv/bin/pytest backend/tests -v
```

## Guidelines

- Keep changes focused and small; one logical change per pull request.
- Never commit credentials, `.env` files, databases, local configs, or screenshots of private libraries.
- If you add, remove, or change a setting, update `docs/SETTINGS.md` in the same pull request.
- Keep user-facing text in `backend/app/static/locales/en.json` (English default) rather than hardcoding strings.
- Pull requests into `main` must pass the `test` CI check in `.github/workflows/docker.yml`.

## iOS companion app

Contributions to the iPhone client belong in [giulio177/sonalis-ios](https://github.com/giulio177/sonalis-ios).
