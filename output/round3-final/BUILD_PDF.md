# Rebuild the final submission

The submission is [BriefReady_Round3_Final_Submission.pdf](BriefReady_Round3_Final_Submission.pdf). The cover, executive summary and clickable index occupy pages 1–3. Pages 4–43 contain the walkthrough, technical diagrams, tests, limitations, participant record and quick-start.

From the repository root run

```sh
python3 -m venv .pdf-venv
source .pdf-venv/bin/activate
python -m pip install reportlab Pillow
python scripts/generate_round3_final.py
```

The script reads the product logo and synthetic screenshots in `screenshots`, `live-verification`, `feature-guide` and `enhanced-evidence/screens`. It writes the PDF and companion SVG diagrams. The hosted recheck used application release `f3b6fee`. The earlier hosted and local demonstrations are identified separately in [the test record](../../TESTING_REPORT.md).

The older 48-page walkthrough in `BriefReady_Round3_Final_Product.pdf` is a historical supplement. Its source is `scripts/generate_round3_submission.py`.
