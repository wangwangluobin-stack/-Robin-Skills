"""UI helpers for selected model calls, review and external scores."""

import difflib
import html
import json

import streamlit as st

import analysis_tools as a
import writing as w


def differences(old, new):
    if max(len(old), len(new)) > 1800:
        return
    spans = []
    for op, i, j, k, l in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if op == "equal":
            spans.append(html.escape(old[i:j]))
        else:
            if i < j:
                spans.append(
                    '<del style="color:#b44437;background:#fff0ef">' + html.escape(old[i:j]) + "</del>"
                )
            if k < l:
                spans.append(
                    '<ins style="color:#126544;background:#e3f6ee">' + html.escape(new[k:l]) + "</ins>"
                )
    st.html(
        '<div style="white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.9">'
        + "".join(spans)
        + "</div>"
    )


def online(blocks, n, profile, final):
    state = st.session_state
    provider = st.selectbox("服务", list(w.PROVIDERS))
    key = st.text_input("API Key", type="password", key="secret_" + provider)
    model = st.text_input(
        "模型名", value="deepseek-flash" if provider == "DeepSeek" else "", key="model_" + provider
    )
    if st.radio("用途", ["生成改写草稿", "全文论证审阅"], horizontal=True) == "全文论证审阅":
        count = sum(map(len, final.values()))
        st.caption(
            f"将当前确认稿全部可编辑段落（{count} 字符）一次发往 {provider}，可能产生费用。长文可能超过模型上下文。"
        )
        if st.button("发送确认稿并审阅论证", disabled=not (key.strip() and model.strip())):
            try:
                state.feedback = (dict(final), w.semantic(final, key, model, provider))
            except Exception:
                st.error("审阅未完成，请核对模型配置、篇幅与额度。")
        if state.get("feedback") and state.feedback[0] == final:
            st.text(state.feedback[1])
            st.download_button("下载审阅意见", state.feedback[1], "comments.txt")
        return
    direction = st.selectbox(
        "编辑方向",
        ["压缩重复论述，突出已有证据", "按研究对象、方法和结果整理句序", "保留作者措辞，仅修正病句与衔接"],
    )
    if profile and st.checkbox("参考样文句长与标点统计，不发送样文"):
        direction += "。参考写作统计：" + json.dumps(profile, ensure_ascii=False)
    ids = st.multiselect(
        "额外段落（默认仅当前段）", [i for i in blocks if i != n], max_selections=19, key=f"batch-{n}"
    )
    selected = [n] + ids
    st.caption(
        f"将向 {provider} 发送 {len(selected)} 个原段，共 {sum(len(blocks[i]) for i in selected)} 字符。每段单独计费，成功后替换所选草稿，已采纳版本保持不变。"
    )
    if st.button("发送所选原段并生成草稿", disabled=not (key.strip() and model.strip())):
        progress = st.progress(0)
        for index, i in enumerate(selected):
            try:
                draft = w.rewrite(blocks[i], key, model, provider, direction)
            except Exception:
                st.error(f"第 {i} 段请求失败，已停止。请核对模型、密钥、网络和额度。之前成功的草稿已保留。")
                break
            state.drafts[i] = draft
            if i == n:
                state.editor = draft
            progress.progress((index + 1) / len(selected))
        else:
            st.success("草稿已生成，请核对后采纳。")


def record(version):
    state = st.session_state
    upload = st.file_uploader(
        "可选 · 导入检测报告（PDF 前十页、DOCX 或 UTF-8 文本）", type=["pdf", "docx", "txt"]
    )
    candidate = None
    if upload:
        try:
            matches = a.scores_from(a.report_text(upload.name, upload.getvalue()))
        except Exception:
            matches = []
        if matches:
            options = {f"{label} · {score}%": (metric, score, label) for metric, score, label in matches}
            label = st.selectbox("选择报告中的指标，确认是全文结果", ["手动填写", *options])
            candidate = options.get(label)
        else:
            st.warning("未识别到支持的百分数标签，请按原报告手填。扫描件暂不支持。")
    with st.form("record-score", clear_on_submit=True):
        platform = st.text_input("平台与检测口径，例如同一平台的本科版")
        if candidate:
            category, score, _ = candidate
            st.text(f"{category} · {score}%")
        else:
            category = st.radio("指标", list(a.LABELS), horizontal=True)
            score = st.number_input("实测百分数", 0.0, 100.0, value=None, step=0.01)
        if st.form_submit_button("记录本版本分数"):
            if platform.strip() and score is not None:
                state.scores.append(
                    {"正文版本": version, "平台": platform.strip(), "指标": category, "实测百分数": score}
                )
                state.scores = a.score_rows(state.scores)
            else:
                st.warning("请填入平台和分数")
    if state.scores:
        if st.button("撤回最后一条记录"):
            state.scores.pop()
        st.dataframe(state.scores, hide_index=True)
        st.caption("按录入顺序与同平台、同指标的上一条比较，负数表示下降。")


def download(identity, terms, version, applied, before, after, blocks):
    state = st.session_state
    record = {
        "version": version,
        "accepted": list(applied),
        "scores": state.scores,
        "overlap_before": [x[:2] for x in before],
        "overlap_after": [x[:2] for x in after],
        "paragraphs": list(blocks),
    }
    progress = {
        "source": identity,
        "terms": terms,
        "drafts": state.drafts,
        "approved": state.approved,
        "scores": state.scores,
    }
    for label, value, name in [
        ("下载进度（含草稿，请私存）", progress, "progress"),
        ("下载记录（无正文）", record, "review"),
    ]:
        st.download_button(
            label,
            json.dumps(value, ensure_ascii=False, indent=2),
            f"{name}-{version}.json",
            "application/json",
        )
