# Robin Skills 1.0

Review Chinese academic drafts locally. On Windows, extract the repository ZIP and double-click start.cmd with Python 3.12 installed. Or run the following from the repository root.

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
```

Start with the demo, paste paragraphs, or open a trusted DOCX. Compare overlapping passages, check reasoning prompts and approve edits individually or in batches. Save the private progress JSON before switching files or closing the browser. Restore it against the identical original file.

Optional DeepSeek and OpenAI calls send selected original paragraphs for rewriting or all editable confirmed paragraphs for semantic review. Calls may incur charges. Validate evidence, attribution, figures, and formatting yourself.

Scores come from user reports. Local overlap counts do not predict detector results. No threshold is guaranteed. See [Chinese instructions](README.md) for limits and [contributing](CONTRIBUTING.md) for tests.
