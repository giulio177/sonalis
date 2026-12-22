## Summary

Describe what this pull request changes and why.

## Related issue

Closes #

## Verification

- [ ] `python -m py_compile backend/app/main.py backend/app/config.py backend/app/models/*.py backend/app/services/*.py`
- [ ] `pytest backend/tests`
- [ ] Updated `docs/SETTINGS.md` if any setting was added or changed
- [ ] Confirmed no secrets, local config, or private media are included
