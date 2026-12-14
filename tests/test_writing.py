import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from docx import Document
from streamlit.testing.v1 import AppTest
from test_checks import word
import writing as w


def test_edit():
    old = '值得注意的是，本文对销售情况进行了分析。“研究结果表明，”[2]下降12.5%。'
    assert w.simplify(old) == '本文分析了销售情况。“研究结果表明，”[2]下降12.5%。'
    assert not w.review(old, w.simplify(old))


@pytest.mark.parametrize("changed", ["-1.3%", "[3]", "显著", "负相关", "GDP", "控制变量"])
def test_guard(changed):
    assert w.review("1.3%[2]不显著正相关CPI解释变量",
                    "1.3%[2]不显著正相关CPI解释变量"+changed if changed != "显著"
                    else "1.3%[2]显著正相关CPI解释变量", ["控制变量"])


def test_overlap():
    sample = "一二三四五六七八九十甲乙"
    assert w.overlap([sample, sample+"。"], sample)[0][:2] == (1, 1)
    assert w.overlap([sample*2])[0][0] == 0


def test_deduplicate():
    line = "本次调查的样本均来自同一地区。"
    assert w.deduplicate({1: line, 2: line+"详细情况见下表。"}) == {2: "详细情况见下表。"}
    assert not w.deduplicate({1: line, 2: line})
    assert not w.deduplicate({1: line[:-1]+"[1]。", 2: line[:-1]+"[1]。其他。"})


def test_roundtrip():
    doc = Document(io.BytesIO(word()))
    line = "值得注意的是，本文对样本期内各季度销售额的变化进行了分析。"
    doc.add_paragraph(line)
    p = doc.add_paragraph(line)
    p.add_run("强调").bold = True
    doc.add_heading("参考文献", 1)
    doc.add_paragraph(line)
    out = io.BytesIO()
    doc.save(out)
    raw = out.getvalue()
    items = w.extract(raw)
    assert len(items) == 1
    revised = w.export(raw, {i: w.simplify(t) for i, t in items.items()})
    final = w.read_word(revised)
    assert final.tables[0].cell(0, 0).text == "100"
    assert len(final.inline_shapes) == 1
    assert final.paragraphs[-1].text == line
    assert final.paragraphs[-4].text == w.simplify(line)
    assert final.paragraphs[-3].runs[-1].bold
    with pytest.raises(ValueError):
        w.export(raw, {next(iter(items)): "10%" + line})


def test_remote_mock():
    with patch("writing.urlopen") as fn:
        fn.return_value.__enter__.return_value = io.BytesIO(json.dumps(
            {"choices": [{"finish_reason": "stop", "message": {"content": "草稿"}}]}).encode())
        assert w.rewrite("仅此段", "fake", "model") == "草稿"
        assert json.loads(fn.call_args.args[0].data)["messages"][1]["content"] == "仅此段"


def test_editor():
    ui = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=60).run()
    assert not ui.exception
    def click(label):
        next(b for b in ui.button if b.label == label).click().run()
        assert not ui.exception
    click("为全文生成本地精简建议")
    click("采纳这一段")
    assert ui.metric[1].value == "1"
    next(f for f in ui.text_input if f.label.startswith("平台")).set_value("示例平台")
    ui.number_input[0].set_value(20.0)
    click("记录本版本分数")
    assert not ui.session_state["scores"][0]["低于20%"]
    click("撤回本段修改")
    assert ui.metric[1].value == "0"
    ui.sidebar.radio[0].set_value("Word 与 CSV 检查").run()
    ui.checkbox[0].check().run()
    assert ui.metric[0].value == "4"
