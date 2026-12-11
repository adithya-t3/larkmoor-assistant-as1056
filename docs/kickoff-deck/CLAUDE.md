# Larkmoor Kickoff

Built with the deck skill. Load `/deck` before any change, one slide or one word, and route every later
iteration in the session through it.

- Source of truth: `build.py`. Never hand-edit `kickoff-deck.pptx`; change `build.py` and rebuild.
- Interpreter: `PY=/Users/tandleadithya/.venvs/deck/bin/python`
- Build: `$PY build.py`
- Gates: `$PY ~/.claude/skills/deck/gates/run_all.py --deck "kickoff-deck.pptx"` must exit 0; fix the slide, never the gate.
- Render, then read every slide: `$PY ~/.claude/skills/deck/scripts/render.py "kickoff-deck.pptx"`
- Theme: `/Users/tandleadithya/.claude/skills/deck/themes/sigmoid.json` (house theme sigmoid). A client cut is a theme swap, never a layout change.
- Rulings and numbers: `DECISIONS.md` and `CANON.md` here when present; the newest ruling wins.
