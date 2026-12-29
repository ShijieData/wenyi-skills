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

## 常见问题 · FAQ

**文易文献库 Skill 收费吗？**  
不收费。文献检索、读摘要、查引文和参考文献核验都面向注册用户免费开放，满足日常科研使用；不想装客户端也可以直接在网页用 [文易文献库](https://www.fintextai.com/literature) 和 [参考文献核验](https://www.fintextai.com/literature/verify)。

**远程服务器、容器或沙箱里弹不出浏览器怎么登录？**  
运行 `login --device`，终端会给出授权链接和 7 位短码，用手机或电脑浏览器打开确认就能继续。

**导出的 DOI 和引文能直接用在论文里吗？**  
可以。官方 DOI 与 GB/T 7714、BibTeX 题录原样保留；核验结果会标出字段冲突和撤稿风险，方便投稿前人工复核。

**开源 Skill 和文易桌面端、文易 CLI 有什么区别？**  
Skill 适合已经习惯在 Codex / WorkBuddy / Claude Code / Cursor 里工作的用户，用来快速查文献、核对引文和同步实证数据。如果要连本机 Stata / R / Python 跑回归、往 Word 里直接插引文或同步 Zotero，可以去 [下载页](https://www.fintextai.com/download) 用文易桌面端或文易 CLI。

---

[Apache-2.0](LICENSE) · [文易官网](https://www.fintextai.com) · [使用文档](https://www.fintextai.com/docs)
