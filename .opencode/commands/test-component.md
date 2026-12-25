---
description: Verify a KivyMD component in the live app.
agent: build
---

Verify the specified KivyMD component against the live app. This repo ships
without an automated suite (see ADR 0003); do not recreate the retired suite.

## Checks

1. Import-check the module in `android_env` (or `myenv` for shared code):

   ```bash
   ./android_env/bin/python -c "import gui.screens.{component_name}"
   ```

2. Run the app with `make run-kivy` and exercise the component directly:
   - Initial render and theme follow `gui/screens/theme.py`
   - Navigation, dialogs, scrolling, and empty/error states
   - Async updates through `gui/async_runner.py`
   - Source-dependent screens against a live source

3. For scraper or source behavior changes, record the live-verification
   transcript in the commit body (URLs/routes exercised and what they returned).

## Component: $ARGUMENTS
