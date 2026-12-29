# 文易 Wenyi Skills

让 **Codex / WorkBuddy / CodeBuddy / Claude Code / Cursor** 直接检索中英文经管文献、核验参考文献，并调用文易实证数据库。文献库免费开放，也可在网页直接使用：[文易文献库](https://www.fintextai.com/literature) · [参考文献核验](https://www.fintextai.com/literature/verify) · [实证数据库](https://www.fintextai.com/database)。

Agent skills from [Wenyi (FintextAI)](https://www.fintextai.com) for economics, finance, and management research. Search Chinese and English papers, verify references, trace citations, and sync empirical datasets directly from your AI coding assistant.

## 安装 · Install

| 客户端 / 平台 | 命令 |
| --- | --- |
| [skills.sh](https://skills.sh) | `npx skills add ShijieData/wenyi-skills` |
| WorkBuddy / [SkillHub](https://skillhub.tencent.com) | `skillhub install wenyi-literature && skillhub install wenyi-data` |
| [ClawHub](https://clawhub.ai) | `clawhub install wenyi-literature && clawhub install wenyi-data` |
| Claude Code | `claude plugin marketplace add ShijieData/wenyi-skills && claude plugin install wenyi@shijiedata` |
| Codex Remote MCP | `codex mcp add wenyi --url https://mcp.fintextai.com/mcp && codex mcp login wenyi` |

需要 Python 3.10+，无需额外装包。

## 包含内容 · Skills

- **[`wenyi-literature`](skills/wenyi-literature/SKILL.md)** — 检索中英文经管核心期刊与学术论文，读取摘要，追踪引文关系，按 DOI 或题录核验参考文献，输出 GB/T 7714 与 BibTeX。
- **[`wenyi-data`](skills/wenyi-data/SKILL.md)** — 检索文易实证数据库，查看变量字典、样本预览与论文测度先例，同步已开通的数据集到本地。

## 使用示例 · Examples

安装后直接用自然语言提问即可：

- “找 5 篇数字化转型与企业创新的中文经管论文，读摘要并按 GB/T 7714 整理引用。”
- “核验这批参考文献的真实性，标出作者或年份冲突，补齐 DOI。”
- “查一下上市公司 ESG 相关的实证数据库，先预览字段和年份范围。”
- “Find recent empirical papers on corporate governance and export BibTeX.”

命令行用法（远程或无浏览器环境加 `--device`）：

```sh
python3 skills/wenyi-literature/scripts/wenyi_lit.py login
python3 skills/wenyi-literature/scripts/wenyi_lit.py search "数字化转型" --scope zh --limit 5
python3 skills/wenyi-literature/scripts/wenyi_lit.py verify --doi 10.1257/aer.90.5.1360
python3 skills/wenyi-data/scripts/wenyi_data.py list --keyword "公司治理"
python3 skills/wenyi-data/scripts/wenyi_data.py sync <DATASET_ID>
```

## 更多工具 · More

如需本地 Stata / R / Python 实证分析、Word 引文直插与 Zotero 同步，可前往 [www.fintextai.com/download](https://www.fintextai.com/download) 下载文易桌面端与文易 CLI。

[Apache-2.0](LICENSE) · [文易官网](https://www.fintextai.com) · [使用文档](https://www.fintextai.com/docs)
