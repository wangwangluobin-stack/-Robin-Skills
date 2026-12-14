# Robin Skills 0.2.0

A local Chinese academic editing workbench. Run from the repository root with Python 3.10+ (3.12 recommended).

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address localhost
```

Start with the demo, paste one paragraph per line, or upload a trusted DOCX. Review local edits and repeated 12-character spans. Approve each change before export. Optional DeepSeek requests send the selected original paragraph with editing instructions and may incur charges. Keep sensitive material offline.

Check citations, meaning, and Word layout manually. Detector results are entered by users. Local overlap counts do not predict detector scores and no threshold is guaranteed.

The sidebar also includes DOCX comparison and CSV checks. Try the CLI with python -m robin_skills data examples/quarters.csv.
