"""Local diagnostics. Only external reports supply detector scores."""

import io
import json
import re
import statistics
import unicodedata
from collections import Counter, defaultdict

from writing import read_word


def style(text):
    sentences = [s.strip() for s in re.split(r"[。！？；\n]+", text) if s.strip()]
    if not sentences:
        return {}
    return {
        "句数": len(sentences),
        "句长中位数": round(statistics.median(map(len, sentences))),
        "超过60字": sum(len(s) > 60 for s in sentences),
        "每句逗号": round(text.count("，") / len(sentences), 1),
    }


def diagnose(blocks):
    """Character bigram Dice, with sparse postings, for lexically close paragraphs."""
    index = defaultdict(list)
    sizes, notes = {}, defaultdict(list)
    for n, text in blocks.items():
        clean = re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text).lower())
        pairs = set(zip(clean, clean[1:]))
        if len(pairs) >= 10:
            matches = Counter(i for pair in pairs for i in index[pair])
            if matches:
                score, other = max((2 * value / (len(pairs) + sizes[i]), i) for i, value in matches.items())
                if score >= 0.62:
                    notes[n].append(f"与第 {other} 段措辞相近，检查是否重复论述")
                    notes[other].append(f"与第 {n} 段相近")
            sizes[n] = len(pairs)
            for pair in pairs:
                index[pair].append(n)
        sentences = re.split("[。！？；\n]", text)
        if any(len(s) > 75 for s in sentences):
            notes[n].append("有超过 75 字的长句，检查主语和分句")
        if re.search("相关|关联", text) and re.search("导致|必然|证明了|引起", text):
            notes[n].append("相关与因果表述并存，核对研究设计")
        if re.search("显著|大幅|明显", text) and not re.search(r"\d|见图|见表", text):
            notes[n].append("核查程度判断的依据或图表出处")
        if re.search("不显著|未通过", text) and re.search("不存在|没有任何|完全无", text):
            notes[n].append("检验未通过，不能据此断言没有效应")
        if re.search("一方面", text) and "另一方面" not in text:
            notes[n].append("核对另一面的论述是否在下文")
    return dict(notes)


LABELS = {
    "AIGC": r"AIGC(?:检测|疑似|生成|风险|总|内容|占比|率|比例|值|得分)*|AI(?:生成|写作|疑似|内容|占比|率|比例|值)+|疑似AI生成(?:文本)?占比|人工智能生成(?:内容)?占比",
    "文字复制比": r"总文字复制比|文字复制比|全文重复率|重复率|总相似比|相似度|复制比",
}


def scores_from(text):
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))[:200000]
    found = []
    for name, label in LABELS.items():
        for match in re.finditer(r"(" + label + r")[:=为]?([0-9]{1,3}(?:\.\d+)?)%", text, re.I):
            value = float(match[2])
            if value <= 100 and (name, value, match[1]) not in found:
                found.append((name, value, match[1]))
    return found[:30]


def report_text(name, raw):
    if len(raw) > 10 * 1024**2:
        raise ValueError("报告限 10 MiB")
    if name.lower().endswith(".pdf"):
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(raw))
        return "\n".join(p.extract_text() or "" for p in pdf.pages[:10])
    if name.lower().endswith(".docx"):
        doc = read_word(raw)
        return "\n".join(
            [p.text for p in doc.paragraphs]
            + [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
        )
    return raw.decode("utf-8-sig")


def score_rows(records):
    previous, rows = {}, []
    for rec in records:
        key = (rec["平台"], rec["指标"])
        score = rec["实测百分数"]
        delta = round(score - previous[key], 3) if key in previous else None
        rows.append({**rec, "较上次（百分点）": delta, "低于20%": score < 20})
        previous[key] = score
    return rows


def restore(raw, identity, blocks):
    if len(raw) > 3000000:
        raise ValueError
    data = json.loads(raw)
    if data["source"] != identity:
        raise ValueError
    edits = {}
    for field in ("drafts", "approved"):
        edits[field] = {int(i): v for i, v in data[field].items()}
        if any(i not in blocks or not isinstance(v, str) for i, v in edits[field].items()):
            raise ValueError
    if not isinstance(data["scores"], list):
        raise ValueError
    rows = []
    for r in data["scores"]:
        platform = r["平台"]
        if (
            not isinstance(platform, str)
            or not isinstance(r["正文版本"], str)
            or r["指标"] not in LABELS
            or not 0 <= r["实测百分数"] <= 100
        ):
            raise ValueError
        rows.append({k: r[k] for k in ("平台", "正文版本", "指标", "实测百分数")})
    if not isinstance(data["terms"], str):
        raise ValueError
    return dict(**edits, scores=score_rows(rows), terms=data["terms"])
