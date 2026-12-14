import io
from pathlib import Path
from docx import Document
from streamlit.testing.v1 import AppTest


def test_upload():
    ui = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=60).run()
    ui.main.radio[0].set_value("上传 Word").run()
    doc = Document()
    doc.add_paragraph("值得注意的是，本文对样本期内各季度销售额的变化进行了分析。")
    buf = io.BytesIO()
    doc.save(buf)
    ui.file_uploader[0].upload("sample.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document").run()
    assert not ui.exception
    assert ui.metric[0].value == "1"
    next(b for b in ui.button if b.label == "采纳这一段").click().run()
    assert not ui.exception
    assert ui.metric[1].value == "1"
