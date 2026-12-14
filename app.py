import hashlib
import json
import re
from pathlib import Path

import streamlit as st
import writing as w

st.set_page_config(page_title="Robin · 论文修订", layout="wide")
st.sidebar.title("Robin Skills")
if st.sidebar.radio("工作区", ["论文修订", "Word 与 CSV 检查"]) == "Word 与 CSV 检查":
    from robin_panel import render
    render()
    st.stop()

st.title("论文修订")
st.caption("先检查重复表达，再逐段确认。默认在运行应用的电脑上处理。仅在点击联网改写时发送选中段落。切换稿件或工作区前请下载成果。")
mode = st.radio("稿件来源", ["示例", "粘贴正文", "上传 Word"], horizontal=True)
raw = None
if mode == "上传 Word":
    uploaded = st.file_uploader("选择 .docx 文件", type="docx")
    if not uploaded:
        st.stop()
    raw = uploaded.getvalue()
    try:
        blocks = w.extract(raw)
    except Exception:
        st.error("读取失败，请使用未加密、格式完整的 Word 文档，大小不超过 16 MiB。")
        st.stop()
    st.caption("仅列出至少 24 字符、格式统一的普通正文段落。其他段落、图表与复杂格式保留原样。段号按 Word 顶层段落计算。")
else:
    text = (Path(__file__).parent / "examples/paper.txt").read_text("utf-8") if mode == "示例" else st.text_area(
        "每段一行，只粘贴待修订的正文", height=180, max_chars=60000)
    blocks = {i: line for i, line in enumerate(text.splitlines(), 1) if line.strip()}
if not blocks:
    st.info("没有可编辑段落。可切换到粘贴正文。")
    st.stop()
if sum(map(len, blocks.values())) > 60000 or len(blocks) > 500:
    st.warning("请按章节处理，每次最多 6 万字符、500 段。")
    st.stop()

identity = hashlib.sha256(raw if raw is not None else text.encode()).hexdigest()
if st.session_state.get("source_id") != identity:
    st.session_state.update(source_id=identity, drafts={}, approved={}, scores=[])
state = st.session_state
with st.expander("添加对照资料和保护术语"):
    ref = st.text_area("对照资料原文（选填，最多 6 万字符）", max_chars=60000, key="ref"+identity)
    terms = re.split("[，,]", st.text_input("需要原样保留的术语，用逗号分隔", key="terms"+identity))
    terms = [t.strip() for t in terms if t.strip()]

duplicates = w.deduplicate(blocks)
if duplicates:
    st.info("这些段落有可合并的重复句，请确认上下文后再删除 · " + "、".join(map(str, duplicates)))
if st.button("为全文生成本地精简建议"):
    for n, original in blocks.items():
        state.drafts.setdefault(n, w.simplify(original))

    st.success("已生成建议，已有草稿保留。请逐段核对后采纳。")
before = w.overlap(blocks.values(), ref)
applied = {n: t for n, t in state.approved.items() if not w.review(blocks[n], t, terms)}
final = {n: applied.get(n, old) for n, old in blocks.items()}
after = w.overlap(final.values(), ref)
cols = st.columns(4)
cols[0].metric("可编辑段落", len(blocks))
cols[1].metric("已采纳", len(applied))
for j, label in enumerate(["跨段重复片段", "与资料重合片段"]):
    cols[j+2].metric(label, sum(r[j] for r in after),
                     delta=sum(a[j]-b[j] for a, b in zip(after, before)), delta_color="inverse")
st.caption("每段内按连续 12 个字母、汉字或数字去重后加总。只比较当前稿件与所填资料。引文也可能命中，请保留出处。此处不计算 AIGC 概率。")
with st.expander("查看各段重复位置"):
    st.dataframe([{"段号": n, "跨段": x, "对照资料": y, "示例片段": " · ".join(samples)}
                  for n, (x, y, samples) in zip(blocks, after)], hide_index=True)
n = st.selectbox("选择段落", list(blocks), format_func=lambda i: f"第 {i} 段 · {blocks[i][:30]}",
                 key="pick"+identity)
old = blocks[n]
field = f"draft-{identity}-{n}"
if field not in state:
    state[field] = state.drafts.get(n, w.simplify(old))
with st.expander("可选 · DeepSeek 联网改写"):
    st.warning("仅将当前原段和编辑指令发往 DeepSeek，可能产生费用。请先移除隐私资料。")
    key = st.text_input("API Key", type="password")
    model = st.text_input("模型名", value="deepseek-flash")
    if st.button("发送当前原段并替换草稿", disabled=not (key and model)):
        try:
            state[field] = w.rewrite(old, key, model)
        except Exception:
            st.error("请求未完成，请核对网络、密钥、模型名称和额度。现有草稿已保留。")
left, right = st.columns(2)
left.subheader("原文")
left.text(old)
if left.button("重置为本地建议"):
    state[field] = w.simplify(old)
if n in duplicates and left.button("预览删除完全重复的句子"):
    state[field] = duplicates[n]
draft = right.text_area("修改稿 · 可直接编辑", key=field, height=205)
state.drafts[n] = draft
issues = w.review(old, draft, terms)
if "\n" in draft or "\r" in draft:
    issues.append("请保留为一个段落")
if draft != old:
    preview = w.overlap([draft if i == n else t for i, t in final.items()], ref)[list(blocks).index(n)]
    right.caption(f"本段草稿 · 跨段重复 {preview[0]} 个片段，资料重合 {preview[1]} 个片段")
for issue in issues:
    st.error(issue)
if draft == old:
    st.info("未发现可直接精简的表达。可手动修改，或选用联网改写。")
st.caption("请复核论证、引文归属与统计结论。每段仅导出最后一次采纳的版本。")
yes, no = st.columns(2)
if yes.button("采纳这一段", type="primary", disabled=bool(issues or old == draft)):
    state.approved[n] = draft
    st.rerun()
if no.button("撤回本段修改", disabled=n not in state.approved):
    del state.approved[n]
    st.rerun()
if n in applied:
    st.success("已采纳当前版本" if applied[n] == draft else "已保留上一版，新修改尚未采纳")
if len(state.approved) > len(applied):
    st.warning("有已采纳的段落不符合当前保护术语要求，已恢复为原文。")

st.divider()
st.subheader("导出与实测记录")
if raw is None:
    output = "\n".join(final.get(i, line) for i, line in enumerate(text.splitlines(), 1)).encode("utf-8-sig")
    name = "revision.txt"
else:
    try:
        output = w.export(raw, applied) if applied else raw
    except Exception:
        st.error("生成文档失败，原件未修改。")
        st.stop()
    name = "revision.docx"
version = hashlib.sha256(json.dumps(final, ensure_ascii=False).encode()).hexdigest()[:12]
st.download_button("下载已确认稿件", output, name)
st.caption(f"正文版本 {version} · 仅记录你从外部平台实际获得的结果。更换原稿或刷新页面前请下载记录。")
with st.form("record-score", clear_on_submit=True):
    platform = st.text_input("检测平台及版本")
    category = st.radio("指标", ["AIGC", "文字复制比"], horizontal=True)
    score = st.number_input("实际报告百分数（%）", 0.0, 100.0, value=None, step=0.01)
    if st.form_submit_button("记录本版本分数") and platform.strip() and score is not None:
        state.scores.append({"正文版本": version, "平台": platform, "指标": category,
                             "实测百分数": score, "低于20%": score < 20})
if state.scores:
    st.dataframe(state.scores, hide_index=True)
report = {"version": version, "accepted": list(applied), "scores": state.scores,
          "overlap_before": [x[:2] for x in before], "overlap_after": [x[:2] for x in after],
          "paragraphs": list(blocks)}
st.download_button("下载修订记录（不含正文）", json.dumps(report, ensure_ascii=False, indent=2),
                   "review.json", "application/json")
