# 文易 Wenyi Skills · 经管学术文献检索、参考文献核验与实证数据库

<p>
  <a href="https://www.fintextai.com">文易官网</a> ·
  <a href="https://www.fintextai.com/literature">公益中英文文献库</a> ·
  <a href="https://www.fintextai.com/literature/verify">参考文献核验</a> ·
  <a href="https://www.fintextai.com/database">实证研究数据库</a> ·
  <a href="https://www.fintextai.com/download">桌面端与 CLI</a> ·
  <a href="https://www.fintextai.com/docs">使用文档</a>
</p>

**文易（Wenyi / FintextAI）官方开源 Agent Skills 仓库**。让 **Codex、WorkBuddy、CodeBuddy、Claude Code、Cursor** 等 AI 编程与科研助手在 30 秒内直连：

- **公益经管学术文献库（`wenyi-literature`）**：面向全网研究者免费开放（按账号公平配额），覆盖 **480 万+ 中文核心期刊**（CSSCI、北大核心、经管顶刊）与 **国际英文学术源（OpenAlex / Crossref）**，支持统一检索、摘要读取、引文与共引追踪、DOI/题录解析、参考文献防幻觉核验（双列匹配 + 4 态撤稿校验），以及标准 **GB/T 7714** 与 **BibTeX** 引文输出。
- **文易实证研究数据库（`wenyi-data`）**：面向经济学、金融学、管理学与会计学实证研究，支持按主题检索面板数据目录、查看变量字典与样本预览、查询论文测度先例，并将免费或已购数据一键同步到本地科研目录。

**Official open-source Agent Skills for [Wenyi (FintextAI)](https://www.fintextai.com)** — built for empirical economics, finance, accounting, and management research across **OpenAI Codex, WorkBuddy, CodeBuddy, Claude Code, and Cursor**:

- **`wenyi-literature` (Free public academic access within fair-use quotas)**: Search 4.8M+ Chinese core journals and international English scholarship, read abstracts, trace citation networks, resolve DOIs, verify bibliographies with retraction checks, and export clean **GB/T 7714** and **BibTeX** citations.
- **`wenyi-data`**: Discover empirical research datasets, inspect variable definitions and sample tables, check paper measurement precedents, and sync free or licensed datasets locally.

---

## 一键安装 · Quick Install

任选一种生态渠道；各市场命令在对应平台上架后生效，安装时请认准发布者 **`ShijieData`**。  
Choose your preferred ecosystem. Registry commands work once listed; always verify the publisher is **`ShijieData`**.

| 平台 / 客户端 · Ecosystem | 安装 / 接入命令 · Command |
| --- | --- |
| **[skills.sh](https://skills.sh)**（通用跨端 · Universal） | `npx skills add ShijieData/wenyi-skills` |
| **WorkBuddy / 腾讯 [SkillHub](https://skillhub.tencent.com)** | `skillhub install wenyi-literature && skillhub install wenyi-data` |
| **[ClawHub](https://clawhub.ai) / OpenClaw** | `clawhub install wenyi-literature && clawhub install wenyi-data` |
| **Claude Code** | `claude plugin marketplace add ShijieData/wenyi-skills && claude plugin install wenyi@shijiedata` |
| **OpenAI Codex（Remote MCP 零安装，服务开放后可用）** | `codex mcp add wenyi --url https://mcp.fintextai.com/mcp && codex mcp login wenyi` |

- **零依赖运行**：全部本地脚本仅依赖 **Python 3.10+ 标准库** 与 HTTPS 网络，无需 `pip install`，每个 Skill 可独立安装运行。
- **浏览器一次登录，30 天有效**：无需手动复制 API 密钥；在桌面终端自动走本地回环 OAuth PKCE，在沙箱、SSH 或无头容器中自动切换 **Device Flow（`login --device`）**，打开官网输入短码确认即可。

---

## 包含的技能 · Included Skills

| Skill | 适用场景 · Use Cases | 核心命令 · Commands | 文档 · Spec |
| --- | --- | --- | --- |
| **`wenyi-literature`** | 中英文经管顶刊检索、文献综述、摘要精读、引文链追踪、参考文献防幻觉核验、撤稿检查、GB/T 7714 / BibTeX 引文生成 | `login`, `whoami`, `search`, `detail`, `citations`, `verify`, `resolve`, `logout` | [skills/wenyi-literature/SKILL.md](skills/wenyi-literature/SKILL.md) |
| **`wenyi-data`** | 实证研究找数据、变量定义与口径核对、样本字段预览、论文使用先例查询、本地面板数据同步 | `login`, `whoami`, `list`, `my`, `info`, `preview`, `literature`, `manifest`, `sync`, `logout` | [skills/wenyi-data/SKILL.md](skills/wenyi-data/SKILL.md) |

---

## 科研对话示例 · Example Prompts

安装完成后，直接在 Codex / WorkBuddy / Claude Code / Cursor 中用自然语言提问即可触发：

- “帮我检索近五年关于**数字化转型与企业全要素生产率**的 10 篇中文经管顶刊论文，读取摘要并按 **GB/T 7714** 输出参考文献清单。”
- “核验我下面这段参考文献列表的真实性，标出作者/年份冲突、可疑编造条目和撤稿风险，并补齐官方 DOI。”
- “查找和这篇论文高度相关的**双向引文与共引文献**，帮我梳理这一脉络的核心奠基论文。”
- “查一下文易数据库里有哪些**上市公司数字化转型、绿色创新或 ESG** 实证数据，先预览字段和时间跨度，再同步我已开通的数据集。”
- “Search recent English and Chinese papers on corporate ESG disclosure and cost of capital, read key abstracts, and output BibTeX with official DOIs.”
- “Verify this reference list against real DOIs and flag metadata conflicts or retractions.”

---

## 命令行快速上手 · CLI Quickstart

在仓库根目录可直接测试或独立运行脚本：

```sh
# 1. 登录授权（本机浏览器 PKCE；无浏览器/容器环境加 --device）
python3 skills/wenyi-literature/scripts/wenyi_lit.py login
python3 skills/wenyi-literature/scripts/wenyi_lit.py whoami

# 2. 中英文文献检索、摘要、引文与核验
python3 skills/wenyi-literature/scripts/wenyi_lit.py search "数字化转型 企业创新" --scope zh --limit 5 --preset ECON_MGMT_FEATURED
python3 skills/wenyi-literature/scripts/wenyi_lit.py search "corporate innovation" --scope en --limit 5
python3 skills/wenyi-literature/scripts/wenyi_lit.py detail --work-id "<WORK_ID>" --citation-style all
python3 skills/wenyi-literature/scripts/wenyi_lit.py citations --work-id "<WORK_ID>" --direction outgoing
python3 skills/wenyi-literature/scripts/wenyi_lit.py verify --doi 10.1257/aer.90.5.1360

# 3. 实证数据库检索、预览与同步
python3 skills/wenyi-data/scripts/wenyi_data.py list --keyword "公司治理"
python3 skills/wenyi-data/scripts/wenyi_data.py my
python3 skills/wenyi-data/scripts/wenyi_data.py preview <DATASET_ID>
python3 skills/wenyi-data/scripts/wenyi_data.py sync <DATASET_ID>
```

---

## 安全、权限与隐私 · Security, Scope & Privacy

1. **最小权限硬隔离**：外部 Skill 授权（`SKILL_OAUTH`）受服务端全局路径白名单限制，**仅可访问文献库（`/api/literature/v2/*`）与数据库目录/已购同步接口**，无法触达官方模型算力、云沙箱、云端复现、账户余额或下单支付接口。
2. **独立凭证隔离**：两项 Skill 仅读写独立的 `~/.wenyi/skill-auth.json`（权限 `0600`，原子写入），**绝不扫描、读取或解密本机其他客户端凭证**；无混淆代码、无第三方包、无远程二进制下载。
3. **30 天固定有效期**：授权满 30 天后到期需回官网重新确认登录；随时在任一脚本执行 `logout` 可立即在服务端吊销会话并清除本地文件。
4. **数据处理说明**：检索与核验请求仅将查询词或待核验题录发送至 `https://www.fintextai.com`；请勿在聊天窗口中手动粘贴访问令牌。数据集同步文件写入 `~/.wenyi/datasets/<id>/`，文献与数据版权归各自权利方所有。

---

## 常见问题 · FAQ

- **文易文献库 Skill 收费吗？**  
  不收费。全部 5 项文献能力（检索、详情摘要、引文追踪、参考文献核验、跨源解析）均面向注册用户公益开放，并在合理科研配额内免费使用；也可以直接在网页端使用 [文易文献库](https://www.fintextai.com/literature) 和 [参考文献核验](https://www.fintextai.com/literature/verify)。
- **在远程服务器、Docker 容器或 Codex 沙箱里弹不出浏览器怎么办？**  
  运行 `login --device`，终端会输出文易设备授权链接（`https://www.fintextai.com/auth/device`）与 7 位短码（如 `WY-XXXX`），在任意手机或电脑浏览器打开确认即可自动完成授权。
- **输出的 DOI 和 GB/T 7714 / BibTeX 引文能直接用于论文投稿吗？**  
  所有官方 DOI（含期刊社注册的标准 DOI）及 GB/T 7714 规范题录均原样保留；核验结果显式区分匹配状态与撤稿覆盖范围，便于人工复核。
- **文易开源 Skill 与文易桌面端 / 文易 CLI 有什么区别？**  
  开源 Skill 专为 Codex、WorkBuddy、Claude Code、Cursor 等第三方 AI 客户端提供轻量化文献与数据接入；若需要本地 Stata/R/Python 实证分析工作台、Word 引文直插、盲审隔离、Zotero 同步或自带科研 Agent，可前往 [文易下载页](https://www.fintextai.com/download) 获取 **文易桌面端** 与 **文易 CLI**。

---

## 本地测试与许可 · Development & License

```sh
python3 -m unittest discover -s tests
```

- 开源协议：[Apache-2.0](LICENSE)
- 维护团队：**势界数据 · 文易（[ShijieData](https://github.com/ShijieData) / [www.fintextai.com](https://www.fintextai.com)）**
- 维护提示：请保持 `skills/wenyi-literature/scripts/wenyi_auth.py` 与 `skills/wenyi-data/scripts/wenyi_auth.py` 两份独立副本完全一致，以确保每个 Skill 单独安装均可直接运行。
