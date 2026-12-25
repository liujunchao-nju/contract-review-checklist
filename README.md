# contract-review-checklist

**两句只差一个“不”，要不要改？** 粘贴“甲方享有最终解释权。双方确认任何一方均不享有最终解释权。”。同一规则应显示两处命中。固定基线后删掉第二句，规则仍命中，原句减少一处。差异只比较命中句，不覆盖整份合同的全部修订。

[在网页复核原句并比较两版](https://liujunchao-nju.github.io/contract-review-checklist/)　粘贴脱敏文本，点击行号回看风险词。选择“以此版为基线”后修改文本，查看新增信号、消失的信号和条款缺口。同一风险词出现多次时逐处定位，附近含否定或限制词会单独提醒。清单要素仍定位首次命中。改动正文会清空人工处置，避免旧结论沿用。导出的复核清单不带合同原句。


[![tests](https://github.com/liujunchao-nju/contract-review-checklist/actions/workflows/tests.yml/badge.svg)](https://github.com/liujunchao-nju/contract-review-checklist/actions/workflows/tests.yml)
[![PyPI version](https://img.shields.io/pypi/v/contract-review-checklist.svg)](https://pypi.org/project/contract-review-checklist/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skill](https://img.shields.io/badge/agent%20skill-npx%20skills%20add-1f4e79.svg)](#安装)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-在线合同速检台-1e3a5f.svg)](https://liujunchao-nju.github.io/contract-review-checklist/)

把中文合同审查的判断标准写成可加载、可生成、可核验的工具：三观四步的分层框架、15 类常见合同的审查清单与条款标准、一份能对着正文跑的速检脚本、一套市场基准区间，以及一个逐条核对过条号的现行法条库。

> 免安装在线体验：[合同三观四步速检与清单台（GitHub Pages，纯本地浏览器运行，合同绝不上传服务器）](https://liujunchao-nju.github.io/contract-review-checklist/)

同时以 [Agent Skill](SKILL.md) 形态分发：`npx skills add` 一行装上，在 Claude Code、Codex、Cursor 等工具里直接用。

## 为什么做这个

合同审查的失误很少来自「不懂法」，多数来自「漏了」。四类失误最常见：

第一类是**层次错位**。上手就改违约金比例的写法，却没发现交易结构本身触碰了强制性规定，条款改得再细也救不回来。审查应当先看交易能不能做，再看合同能不能生效，最后才逐条抠文字。

第二类是**整类条款缺失**。合同写了争议解决，却漏了通知与送达；写了保密，却没约定合同终止后是否延续。这类漏项不影响合同成立，但会在争议发生时让当事人陷入被动。

第三类是**条号记错**。违约金调减的量化标准在司法解释第六十五条，格式条款的认定要件在民法典第四百九十六条第一款，名实不符的认定规则在司法解释第十五条。这些条号靠记忆写，迟早出错；一旦写进意见书，专业性就打了折扣。

第四类是**立场没定**。同一条款对甲方是优势、对乙方就是风险。责任上限写低，卖方觉得省事、买方觉得要命。不先定立场就下结论，结论必然摇摆。

这个仓库针对这四点，给出四件东西：一份分层可勾选的清单（可按甲方或乙方切换视角）、一个照着清单跑的速检脚本、一套市场基准区间，以及一个把法条引用变成白名单的校验机制。

## 安装

作为 Python 包（已发布至 PyPI）：

```bash
pip install contract-review-checklist
```

从源码开发安装：`pip install -e .`。

作为 Agent Skill：

```bash
npx skills add https://github.com/liujunchao-nju/contract-review-checklist
```

零运行时第三方依赖（内置预编译 `bundle.json`；开发期编辑 YAML 可选安装 `PyYAML`）。Python 3.9 及以上。不调用任何模型，不需要 API Key，可完全离线运行。

## 用法

```bash
# 列出全部合同类型
crc list

# 查看某类型的定位与法条依据
crc show --type sales

# 生成一份可勾选的空白审查清单（Markdown 或离线 HTML）
crc checklist --type sales --out 买卖合同审查清单.md
crc checklist --type sales --party 乙方 --format html --out 审查清单.html

# 对照清单速检一份合同正文（支持 .md / .txt / .docx，--type auto 可自动识别合同类型）
crc detect --file 合同.docx
crc audit --type auto --file 合同.docx --party 乙方
crc audit --type sales --file 合同.md --party 乙方 --format html --out 速检报告.html
crc audit --type sales --file 合同.md --format json

# Word 原生交付：写入批注副本 / 写入原生 Track Changes（<w:del>/<w:ins>）修订红线 / 导出谈判备忘录
crc audit --type auto --file 合同.docx --party 乙方 --annotate-docx 合同_已批注.docx
crc audit --type auto --file 合同.docx --party 乙方 --redline-docx 合同_修订红线.docx --playbook 谈判备忘录.md

# 对比两版合同（支持 .docx / .md），检出段落修订、数值条款漂移与新增风险信号
crc diff --old 合同_v1.docx --new 合同_v2.docx --party 乙方 --format html --out 版本对比.html

# 启动零依赖 MCP Server（供 Claude Desktop / Cursor / Codex 直接调用）
crc mcp

# 查看市场基准区间，或某一项的完整阈值
crc bench
crc bench --key penalty-ratio

# 查看法条库，或某一条的原文
crc laws
crc laws --key 民法典第585条

# 校验全部数据文件的结构与法条引用
crc verify
```

`audit` 做三件事：对照条款标准看哪些必备条款没有出现，扫描风险信号词，以及把量化条款与市场基准区间比对。它只做提醒不判分：关键词没命中的条款可能只是换了表述，命中也不等于条款写得没问题。它的用处是把「整类条款漏写」这种低级失误挡在交付之前。退出码 0 为未见硬伤，1 为存在待处理项。

以 `examples/contract_sample.md` 为例，这份示例合同刻意留了缺口，按乙方立场速检的结果是：

```
合同类型：买卖合同（sales）　审查立场：乙方
条款标准：10 项，命中 5 项，覆盖率 50.0%

必备条款未见（5 项）：
  - 争议解决条款
  - 保密条款
  - 不可抗力条款
  - 通知与送达条款
  - 所有权与风险转移条款

风险信号（2 处）：
  - [重要] 最终解释权条款（命中：最终解释权）　第 33 行
      由一方单方保留解释权，属于加重对方责任、排除对方主要权利的格式条款，可能不成为合同内容。
  - [重要] 违约金畸高（命中：按合同总额的百分之五十）　第 29 行
      明显超出可预见损失的违约金，对方可请求调减，超过损失百分之三十的一般会被认定过高。

量化条款与基准区间比对：
  - [偏严] 违约金比例：50%（第 29 行）
      区间：常规 不超过 30%；偏严 30% 至 50%；危险 超过 50%
      超过损失百分之三十的一般会被认定过分高于损失，对方可请求调减。
      依据：民法典第585条；合同编通则解释第65条
  - [常规] 质量保证期：12个月（第 25 行）
      区间：常规 12 个月及以上；偏严 6 至 12 个月；危险 不足 6 个月
      质保期过短会把验收后暴露的瑕疵风险转嫁给买方，应与标的物的合理使用寿命匹配。
      依据：民法典第615条；民法典第621条

结论：存在需处理项，见上。
```

Python API：

```python
from crc import audit, compose, load_laws, render_checklist_html, verify_references

print(render_checklist_html(compose("lease", "乙方")))   # 一份乙方视角的 HTML 可勾选清单
result = audit("sales", open("合同.md", encoding="utf-8").read(), party="乙方")
print(result["missing_required"])
print(result["benchmarks"])                              # 偏离基准区间的量化条款
print(verify_references(["民法典第585条"]))                # 校验引用是否在核验库内
print(load_laws()["民法典第496条"]["text"])                # 取回条文原文
```

## 与市面工具的对比

| 维度 | contract-review-checklist (v0.3) | 重型全栈平台（如 OnlyOffice + 向量库） | 纯提示词型 AI 审查 |
|---|---|---|---|
| 部署与离线运行 | 零运行时第三方依赖、零数据库、零 API Key、全离线 | 需 Docker / 向量库 / 办公套件后端 | 强依赖云端 LLM |
| 法条准确性 | 63 条白名单强校验，CI 守护条号不出错 | 依赖检索召回 | 易编造旧法条号 |
| Word 原生交付 | 支持 `.docx` 解析、原生批注写回与 `<w:del>/<w:ins>` Track Changes 修订红线 | 需重型办公服务 | 仅输出纯文本建议 |
| 版本对比与漂移检测 | 内置 `crc diff`，自动识别数值条款变动与新增风险信号 | 部分商业版支持 | 易漏微调数字 |
| 立场翻转与谈判策略 | 甲方/乙方视角动态翻转风险等级，一键输出谈判备忘录 | 需手工配置 | 立场易摇摆 |
| Agent 协议接入 | 内置零依赖 MCP Server（6 个工具）+ Agent Skill | 少数支持 | 无结构化工具契约 |

### MCP Server 接入（Claude Desktop / Cursor / Windsurf / Codex）

```json
{
  "mcpServers": {
    "contract-review-checklist": {
      "command": "crc",
      "args": ["mcp"]
    }
  }
}
```

## 支持的合同类型

| 类型标识 | 名称 | 分类 |
| --- | --- | --- |
| `common` | 通用审查项 | 基础 |
| `nda` | 保密协议 | 基础 |
| `sales` | 买卖合同 | 物权类 |
| `lease` | 租赁合同 | 物权类 |
| `service` | 承揽与服务合同 | 服务类 |
| `work` | 承揽合同 | 服务类 |
| `entrust` | 委托合同 | 服务类 |
| `property` | 物业服务合同 | 服务类 |
| `loan` | 借款合同 | 金融类 |
| `guarantee` | 保证合同 | 金融类 |
| `labor` | 劳动合同 | 劳动类 |
| `equity` | 股权转让合同 | 公司类 |
| `capital_increase` | 增资扩股协议 | 公司类 |
| `tech` | 技术开发合同 | 技术类 |
| `construction` | 建设工程合同 | 建设工程 |

生成清单时，通用审查项会与该类型的专属项合并，通用项在前。新增一个合同类型不需要改代码，在 `crc/data/contracts/` 下加一个 YAML 文件即可。

## 三观四步与立场

审查分四步走，前三步对应宏观、中观、微观三个层次：

| 步骤 | 层次 | 要回答的问题 |
| --- | --- | --- |
| 定立场 | — | 我代表哪一方？市场地位如何？必守项与可谈项是什么？ |
| 宏观 | 交易结构 | 这笔交易本身能不能做、由谁做、要不要批？ |
| 中观 | 合同形式 | 这份合同能不能生效、好不好用？ |
| 微观 | 条款文本 | 每一条写得对不对、全不全、能不能执行？ |

立场不是装饰。指定 `--party` 后，同一条审查项会给出不同的提示，风险等级也可能翻转。例如「损失赔偿范围是否排除间接损失」，中立口径是重要风险；站到乙方，它升级为致命风险。再如保证方式未明确，对债权人（甲方）是致命，对保证人（乙方）反而只是重要。

风险分四级：致命、重要、一般、提示。

## 数据文件

```
crc/data/
  dimensions.yaml         三观四步审查框架、风险四级定义与审查纪律
  laws.yaml               经核验的法条库（引用白名单）
  benchmarks.yaml         市场基准区间与法律上限的参照值
  contracts/
    common.yaml           通用审查项与通用条款标准
    sales.yaml            买卖合同专属审查项与条款标准
    ...                   其余合同类型
```

每份合同类型的 YAML 包含三部分：

- `checks.macro` / `checks.meso` / `checks.micro`：三个层次的审查项，每项带风险等级与法条依据，可选带 `party_notes`（按立场的提示）与 `risk_by_party`（按立场的风险等级）；
- `clauses`：条款标准，列出必备要素、常见问题与关键词（关键词用于速检匹配），多数附带 `redline` 建议文本；
- `red_flags`：风险信号词及其说明。

## 法条核验

`crc/data/laws.yaml` 是唯一合法的引用来源。清单里每一处 `basis` 都必须以 key 的形式出现在这个文件中，否则 `crc verify` 会报错，单元测试也会失败。

条文原文通过法律数据库按「法规名称 + 条号」逐条调取，返回结果均带现行有效标记，核验日期记录在文件头部。当前收录 63 条，覆盖民法典总则与合同编、典型合同分编、民法典合同编通则司法解释、劳动合同法与公司法（2023 修订）。

这样做的意义在于：意见书里写下的每一个条号，都是查过的，不是想起来的。同时也便于日后维护，法律修订时只需更新这一个文件，引用错误会立刻在测试中暴露。

一个实际的例子：合同编通则司法解释中，认定合同性质应以内容而非名称为准的规则在**第十五条**，而第十四条处理的是同一交易订立多份合同与虚假意思表示。两者常被混用，本仓库以调取的原文为准。

## 市场基准区间

`crc/data/benchmarks.yaml` 收录 9 项量化条款的参照区间：违约金比例、质量保证期、检验与验收期、付款账期、自动续约的提前通知期、竞业限制期限、保密期限、租赁期限、借款年利率。

**它与法条库性质不同，必须分清：**

- `laws.yaml` 是法律规定，条号与原文一一对应，引用错误是硬错误；
- `benchmarks.yaml` 是市场惯例区间与法律硬性上限的参照值，**不是法律规定**，只用于发现明显离谱的条款，不得当作谈判依据或裁判标准写进对外文件。

标注 `legal_limit` 的项（竞业限制二年、租赁期限二十年）是法律上限，超出部分不发生效力；其余为惯例参照，偏离只提示复核。扫描时按最不利取值判断，属保守口径，结论须人工复核。

## HTML 产物

`--format html` 生成的清单与报告均为单文件自包含：内联 CSS 与 JS，不引用任何外部资源，双击即可离线打开。清单带勾选框与核对进度条，报告带覆盖率指标卡、三级证据表格、风险清单与基准比对表。CI 中有一步专门校验产物不含 `http://` 与 `https://` 引用。

## 方法论出处

分层框架借鉴了《合同起草审查指南：三观四步法》（何力、常金光）的宏观、中观、微观分层思路，并改写为面向审查场景的四步：定立场、宏观审查、中观审查、微观条款审查。

法条依据一律以现行有效的《中华人民共和国民法典》（2021 年 1 月 1 日施行）、《最高人民法院关于适用〈中华人民共和国民法典〉合同编通则若干问题的解释》（法释〔2023〕13 号）、《中华人民共和国劳动合同法》（2012 修正）与《中华人民共和国公司法》（2023 修订）为准。

基准区间取自中国内地民商事交易的常见做法与上述法律中的硬性上限，属惯例参照，不构成法律意见。

## 开发

```bash
pip install -e ".[dev]"
python -m pytest -q
```

主分支测试 105 项，覆盖法条库结构（含 106 条统一法条库）、清单合成与立场切换、自动合同分类、三级证据与多处命中/否定语境对齐、跨条款一致性诊断、基准阈值判定（含千分比/万分比与半年/半月换算）、DOCX 批注与无损原生 Track Changes 修订红线、版本对比漂移检测、谈判备忘录、UTF-8 紧凑 MCP Server、HTML 产物自包含性与数据一致性。其中 `test_all_basis_references_verified`、`test_benchmarks_basis_all_verified` 与 `test_key_article_correspondence` 用于守住条号的准确性。

## 免责声明

详见根目录 [DISCLAIMER.md](DISCLAIMER.md)。本工具提供的是审查框架与清单，不构成法律意见。条款标准给的是常见做法与必备要素，建议文本须替换变量后再用；基准区间只用于定位偏离，不是裁判标准。具体交易需要结合事实判断。涉及重大利益的合同，请咨询执业律师。

## 许可

MIT
