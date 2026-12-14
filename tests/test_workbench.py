import io
import json
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from docx import Document
from streamlit.testing.v1 import AppTest
from pypdf import PdfWriter

import analysis_tools as a
import writing as w
from test_checks import word


def test_near():
    one = "考虑各地区人口与收入差异后，我们选取相同时间范围内的季度销售额。"
    warnings = a.diagnose({1: one, 2: one.replace("季度", "月度"), 3: "存在相关性证明了政策导致增长。"})
    assert "第 1 段" in warnings[2][0]
    assert "因果" in warnings[3][0]
    assert a.style("第一句。第二句。")["句长中位数"] == 3


def test_report():
    doc = Document()
    t = doc.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "AIGC检测率"
    t.cell(0, 1).text = "19.50％"
    out = io.BytesIO()
    doc.save(out)
    assert a.scores_from(a.report_text("report.docx", out.getvalue()))[0][:2] == ("AIGC", 19.5)
    assert a.scores_from("本期增长12%，总文字复制比：20.1%，重复率101%。")[0][:2] == ("文字复制比", 20.1)
    assert not a.scores_from("样本90%，总文字复制比：200%")
    pdf = PdfWriter()
    pdf.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    pdf.write(out)
    assert not a.scores_from(a.report_text("scan.pdf", out.getvalue()))


def test_series():
    rows = a.score_rows(
        [
            {"平台": p, "指标": i, "实测百分数": v}
            for p, i, v in [
                ("甲", "AIGC", 40),
                ("甲", "文字复制比", 25),
                ("乙", "AIGC", 15),
                ("甲", "AIGC", 19.5),
            ]
        ]
    )
    assert [r["较上次（百分点）"] for r in rows] == [None, None, None, -20.5]


def test_preserve():
    doc = Document(io.BytesIO(word()))
    doc.sections[0].header.paragraphs[0].text = "标题"
    doc.add_paragraph("值得注意的是，本文对本地区季度销售额的变化情况进行了分析。")
    buf = io.BytesIO()
    doc.save(buf)
    raw = buf.getvalue()
    out = w.export(raw, {i: w.simplify(t) for i, t in w.extract(raw).items()})
    with ZipFile(io.BytesIO(raw)) as old, ZipFile(io.BytesIO(out)) as new:
        assert old.namelist() == new.namelist()
        assert all(old.read(k) == new.read(k) for k in old.namelist() if k != "word/document.xml")
    assert w.plain("正文\n参 考 文 献：\n[1] 作者") == {1: "正文"}


@pytest.mark.parametrize("edit", ["12亿元", "13万元", "12万元\n", "12万元>"])
def test_numbers(edit):
    assert w.review("12万元", edit)


def app():
    return AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60).run()


def click(ui, label):
    next(b for b in ui.button if b.label == label).click().run()
    assert not ui.exception


def test_resume():
    ui = app()
    raw = json.dumps(
        {
            "source": ui.session_state["source_id"],
            "terms": "",
            "drafts": {"1": "保留的草稿"},
            "approved": {},
            "scores": [],
        }
    ).encode()
    with pytest.raises(ValueError):
        a.restore(raw, "different", {1: "text"})
    ui.sidebar.file_uploader[0].upload("progress.json", raw, "application/json").run()
    click(ui, "恢复并覆盖当前草稿")
    assert ui.session_state["drafts"][1] == "保留的草稿"
    assert ui.error


def test_report_upload():
    ui = app()
    ui.main.file_uploader[0].upload("report.txt", "AIGC率:19.99%".encode(), "text/plain").run()
    assert not ui.exception
    ui.selectbox[-1].select_index(1).run()
    next(t for t in ui.text_input if t.label.startswith("平台")).set_value("示例")
    click(ui, "记录本版本分数")
    assert ui.session_state["scores"][0]["低于20%"]
    click(ui, "撤回最后一条记录")
    assert ui.session_state["scores"] == []


def test_batch():
    ui = app()
    ui.text_input(key="secret_DeepSeek").set_value("placeholder")
    ui.multiselect[0].select(2).run()
    with patch("writing.rewrite", side_effect=lambda text, *args: w.simplify(text)) as model:
        click(ui, "发送所选原段并生成草稿")
        assert model.call_count == 2
    assert ui.session_state["approved"] == {}
    assert len(ui.session_state["drafts"]) == 2
    click(ui, "采纳这一段")
    click(ui, "撤销上一次采纳或撤回")
    assert ui.session_state["approved"] == {}


def test_semantic():
    with patch("writing.urlopen") as fn:
        fn.return_value.__enter__.return_value = io.BytesIO(
            json.dumps(
                {"choices": [{"finish_reason": "stop", "message": {"content": "核对第 2 段。"}}]}
            ).encode()
        )
        assert w.semantic({2: "段落"}, "fake", "example", "OpenAI") == "核对第 2 段。"
        request = fn.call_args.args[0]
        assert request.full_url == w.PROVIDERS["OpenAI"]
        assert "段落" in json.loads(request.data)["messages"][1]["content"]


def test_switch():
    ui = app()
    ui.text_area(key="editor").set_value("新的草稿").run()
    ui.selectbox[0].select(2).run()
    assert ui.session_state["editor"] != "新的草稿"
    ui.selectbox[0].select(1).run()
    assert ui.session_state["editor"] == "新的草稿"
