# Rebuild the Round 3 report

The report is laid out programmatically in [scripts/generate_round3_submission.py](../../scripts/generate_round3_submission.py). Body copy, layouts, vector workflow diagrams, captions and link destinations are editable there. The logo and browser screen captures are ordinary local artifacts that the script embeds at render time.

From the package root:

```bash
python3 -m venv .pdf-venv
source .pdf-venv/bin/activate
python -m pip install reportlab Pillow
python scripts/generate_round3_submission.py
```

The output is `output/round3-final/BriefReady_Round3_Final_Product.pdf`. The local screenshots are in the adjacent `screenshots/` directory, and production captures are in `live-verification/`. They use synthetic identities and omit credential reveal pages. The older Northstar audit screenshots preserved for the approval and reversal sequence use the same synthetic scenario. The production verification report identifies both deployed revisions.

The QA directory includes the local regression and build logs, proof of the migration, an exported project brief, and a rendering of every report page. `TESTING_REPORT.md` describes the scope and limitations of each verification run.
