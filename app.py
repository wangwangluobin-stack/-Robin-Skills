import hashlib
import json
import re
from pathlib import Path

import streamlit as st

import analysis_tools as a
import workspace_ui as ui
import writing as w

st.set_page_config(page_title="Robin · 论文修订", layout="wide")
state = st.session_state
st.sidebar.title("Robin Skills")
if st.sidebar.radio("工作区", ["论文修订", "Word 与 CSV 检查"]) == "Word 与 CSV 检查":
    from robin_panel import render

    render()
    st.stop()

st.title("论文修订")
st.caption("本地建议 → 核对改动 → 下载确认稿。只有主动发送才会调用模型。切换原稿或关闭页面前请下载进度。")
mode = st.radio("稿件来源", ["示例", "粘贴正文", "上传 Word"], horizontal=True)
raw = None
if mode == "上传 Word":
    upload = st.file_uploader("原稿 · DOCX，最多 16 MiB", type="docx")
    if not upload:
        st.stop()
    raw = upload.getvalue()
    st.caption("段号按顶层段落计算。短段、复杂格式、图表和识别出的参考文献区不参与改写。")
else:
    text = (
        (Path(__file__).parent / "examples/paper.txt").read_text("utf-8")
        if mode == "示例"
        else st.text_area("每段一行，只粘贴正文", height=160, max_chars=60000)
    )
    if not text.strip():
        st.stop()
identity = hashlib.sha256(raw if raw is not None else text.encode()).hexdigest()
if state.get("source_id") != identity:
    try:
        items = w.extract(raw) if raw is not None else w.plain(text)
    except Exception:
        st.error("请检查文件是否为完整、未加密的 DOCX。")
        st.stop()
    state.update(
        source_id=identity,
        blocks=items,
        drafts={},
        approved={},
        scores=[],
        term_input="",
        current=None,
        sample="",
        ref="",
        previous=None,
        feedback=None,
    )
blocks = state.blocks
if not blocks or sum(map(len, blocks.values())) > 60000 or len(blocks) > 500:
    st.warning("没有适用的正文或超出限制。请按章节粘贴，每次最多 6 万字符、500 段。")
    st.stop()

with st.sidebar.expander("恢复上次进度"):
    saved = st.file_uploader("先打开同一原稿，再选择 progress 文件", type="json")
    if st.button("恢复并覆盖当前草稿", disabled=saved is None):
        try:
            restored = a.restore(saved.getvalue(), identity, blocks)
            state.term_input = restored.pop("terms")
            state.update(**restored, current=None, previous=None)
            st.success("已恢复")
        except Exception:
            st.error("原稿不匹配或进度文件损坏。")
with st.sidebar.expander("对照资料与写作样本"):
    reference = st.text_area("对照资料原文", key="ref", max_chars=60000)
    sample = st.text_area("自己的写作样本（仅统计句长和标点）", key="sample", max_chars=10000)
    profile = a.style(sample)
    if profile:
        st.write("样文", profile)
        st.write("原稿", a.style("\n".join(blocks.values())))
term_input = st.sidebar.text_input("保护术语 · 逗号分隔", key="term_input", max_chars=1000)
terms = [s.strip() for s in re.split("[，,]", term_input) if s.strip()]
if st.sidebar.button("为全文生成本地精简建议"):
    for i, source in blocks.items():
        state.drafts.setdefault(i, w.simplify(source))
    st.sidebar.success("已生成，保留已有草稿。")

applied = {i: t for i, t in state.approved.items() if not w.review(blocks[i], t, terms)}
final = {i: applied.get(i, t) for i, t in blocks.items()}
before = w.overlap(blocks.values(), reference)
after = w.overlap(final.values(), reference) if applied else before
notes = a.diagnose(final)
duplicates = w.deduplicate(blocks)
for i in duplicates:
    notes.setdefault(i, []).append("有完全重复句")
cols = st.columns(4)
cols[0].metric("可编辑段落", len(blocks))
cols[1].metric("已采纳", len(applied))
for j, label in enumerate(["跨段重复片段", "资料重合片段"]):
    cols[j + 2].metric(
        label,
        sum(x[j] for x in after),
        delta=sum(x[j] - y[j] for x, y in zip(after, before)),
        delta_color="inverse",
    )
with st.expander("全文检查 · 重复位置和论证提醒"):
    st.caption(
        "连续 12 字窗口按段内去重后加总。相近提醒依据相邻字对重合，需核对上下文。均不代表 AIGC 分数或查重率。"
    )
    st.dataframe(
        [
            {
                "段号": i,
                "跨段": x,
                "资料": y,
                "片段": " · ".join(samples),
                "提醒": "；".join(notes.get(i, [])[:4]),
            }
            for i, (x, y, samples) in zip(blocks, after)
        ],
        hide_index=True,
    )

n = st.selectbox(
    "当前段落", list(blocks), format_func=lambda i: f"第 {i} 段 · {blocks[i][:32]}", key="pick" + identity
)
old = blocks[n]
if state.current != n or "editor" not in state:
    state.editor = state.drafts.get(n, applied.get(n, w.simplify(old)))
    state.current = n
if n in notes:
    st.info("；".join(notes[n][:4]))
with st.expander("可选 · 联网改写与全文论证审阅"):
    ui.online(blocks, n, profile, final)
left, right = st.columns(2)
left.subheader("原文")
left.text(old)
if left.button("重置为本地建议"):
    state.editor = w.simplify(old)
if n in duplicates and left.button("预览删除完全重复句"):
    state.editor = duplicates[n]
draft = right.text_area("修改稿 · 可直接编辑", key="editor", height=180)
state.drafts[n] = draft
issues = w.review(old, draft, terms)
for issue in issues:
    st.error(issue)
if draft != old:
    ui.differences(old, draft)
    if draft != applied.get(n) and n in applied:
        st.caption("草稿已变更，下载时仍使用上次采纳的版本。")
else:
    st.caption("暂无改动。可手动修改或使用联网编辑。")
if len(applied) < len(state.approved):
    st.warning("保护检查未通过的已采纳段落已暂时恢复原文。")
yes, no = st.columns(2)
if yes.button(
    "采纳这一段", type="primary", disabled=bool(issues or draft == old or applied.get(n) == draft)
):
    state.previous = dict(state.approved)
    state.approved[n] = draft
    st.rerun()
if no.button("撤回本段修改", disabled=n not in state.approved):
    state.previous = dict(state.approved)
    del state.approved[n]
    st.rerun()

with st.expander("批量核对 · 仅采纳勾选段落"):
    pending = [i for i in blocks if state.drafts.get(i, final[i]) != final[i]]
    if pending:
        rows = [
            {
                "采纳": False,
                "段号": i,
                "原文": blocks[i],
                "草稿": state.drafts[i],
                "拦截原因": "；".join(w.review(blocks[i], state.drafts[i], terms)),
            }
            for i in pending
        ]
        chosen = st.data_editor(rows, disabled=["段号", "原文", "草稿", "拦截原因"], hide_index=True)
        if st.button("采纳勾选项"):
            accepted = {row["段号"]: row["草稿"] for row in chosen if row["采纳"] and not row["拦截原因"]}
            if accepted:
                state.previous = dict(state.approved)
                state.approved.update(accepted)
                st.rerun()
            else:
                st.warning("请勾选已通过保护检查的段落。")
    else:
        st.caption("暂无待审改动。")
    if st.button("撤销上一次采纳或撤回", disabled=state.previous is None):
        state.approved = state.previous
        state.previous = None
        st.rerun()

st.divider()
version = hashlib.sha256(json.dumps(final, ensure_ascii=False).encode()).hexdigest()[:12]
st.subheader("导出确认稿")
st.caption(f"版本 {version} · 只有已采纳的改动会导出。请复核引文、结论与分页。")
with st.expander("外部检测报告 · 录入与比较"):
    ui.record(version)
try:
    if raw is None:
        output = "\n".join(final.get(i, line) for i, line in enumerate(text.splitlines(), 1)).encode(
            "utf-8-sig"
        )
        ext = "txt"
    else:
        if state.get("export_id") != (identity, version):
            state.output = w.export(raw, applied) if applied else raw
            state.export_id = (identity, version)
        output = state.output
        ext = "docx"
    st.download_button("下载确认稿", output, f"Robin-{version}.{ext}", type="primary")
except Exception:
    st.error("导出失败，原稿未改变。请先保存进度并检查段落内容。")
ui.download(identity, term_input, version, applied, before, after, blocks)
