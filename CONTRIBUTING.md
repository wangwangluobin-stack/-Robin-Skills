# 如何贡献

请使用合成数据复现问题，在 Issue 中写明系统、Python 版本、命令、预期和实际结果。避免提交个人报告、密钥或带真实列名的日志。

修复前先添加能复现问题的测试，再修改对应模块。论文修订使用 writing.py 与 analysis_tools.py，界面使用 app.py 与 workspace_ui.py。在此目录运行以下命令。

```bash
python -m pip install -r requirements.txt pytest
python -m pytest -q tests
```

修改界面时补充 Streamlit 交互测试。提交时说明行为变化、限制和第三方来源。新版本应重新安装本地包。
