# 输出契约

## `result.json`

顶层的键就是"这次交付了什么、凭什么说它可靠"：

| 键 | 内容 |
| --- | --- |
| `case_id` / `status` / `built_at` | 案例标识、`success`/`partial`/`failed`、构建时间（`--built-at` 固定时逐字节可复现） |
| `task` | 从 `task.md` 摘的任务原文，便于回溯"要我做的是哪几件事" |
| `contract` | `output_contract`（案例要求的字段）、`style`、`citation_system`、`actions` |
| `sources` | 每个来源的 `source_id`/`title`/`doi`/`authors`/`license`/`path`/`sha256` |
| `manuscript` | 输入格式、块数、句数、字符数、引用前后对比、预览产物名 |
| `citations` | 槽数、resolved/unresolved 条数、插入数、`numbering.order` 与 `numbers` |
| `bibliography` | 样式、输出条数、输入条数、合并数、`gaps`（缺字段）、`artifacts` |
| `dedup` | 输入/输出条数、merges/reviews/refusals 计数、日志文件名 |
| `verification` | 判定总数、各等级计数、离群数、`reasons` 分布 |
| `changes` | 改动段落数、引用改动数、日志文件名 |
| `uncertainty` | 待议事项数、按类计数、产物名、`limits`（已知边界） |
| `actions` | 五个动作各自 `status`/`count`/`note` |
| `qa` | 检查数、error/warning 数、`failed` 列表 |
| `pipeline` | 十步各自 `ok`/`failed` |
| `outputs` | 每个产物的 `path`/`bytes`/`sha256` |

`status` 的判定：有 audit error → `failed`；有 `declined` 动作 → `partial`；否则 `success`。
**"看起来对"不构成 `success`。**

## 12 个产物

| 文件 | 关键内容 |
| --- | --- |
| `manuscript.revised.md` | 标记已换样式，参考文献表在 `## References` |
| `manuscript.revised.docx` | 同一份 segment 列表直写 OOXML，上标是真上标（运行时生成，不随示例包提交） |
| `manuscript.revised.html` | 内嵌 CSS，`.marker` 上标，双击即看 |
| `references.<style>.txt` | 仅被引用的条目，按编号顺序 |
| `references.normalised.bib` | 归一化字段 + `note` 里记合并来源 |
| `citation-map.csv` | 14 列：编号、record、raw_key、DOI、模式、状态、支撑、块、句、章节、locator、claim、依据 |
| `citation-map.json` | 同上，结构更完整（含 basis 数组） |
| `dedup-log.json` | 每次决策的完整信号 |
| `dedup-log.md` | 三张表：合并 / 送审 / 拒绝 |
| `verification.json` | 逐条：状态、支撑度、分数、证据、理由 |
| `change-log.json` | 每个改动段落的 before/after 哈希 + 逐标记 before/after |
| `uncertainty.json` | 七类待议事项，每条带定位与建议动作 |

外加 `result.json`、`qa-report.json`、`SHA256SUMS`（示例包内以 `SHA256SUMS.txt` 后缀随包）。`SHA256SUMS` 覆盖全部文本产物 ——
改一个字都能被发现，这不是防篡改，是让"我改过"这件事无法沉默。

## 31 项审计

审计读**渲染后的 markdown**，不读计划：计划对、渲染错，是最常见的失败。

### 22 项 error（任何一项失败 → `status: failed`）

| ID | 检查 |
| --- | --- |
| `RESULT_CONTRACT` | `result.json` 有 `case_id`、`status` 和案例要求的每个键 |
| `MANUSCRIPT_PRESERVED` | 输入的每一句都还在（去掉引用标记后逐句比对） |
| `MARKER_RESOLVES` | 每个标记的数字落在 1..N |
| `NUMBERING_FIRST_APPEARANCE` | 编号按首次出现顺序 |
| `NUMBERING_CONTIGUOUS` | 恰好 1..N，组内不重复 |
| `LIST_MATCHES_MARKERS` | 列表条数=编号集合、且升序 |
| `MARKER_IN_CLAIM_SENTENCE` | 标记落在承载论断的那句的偏移内 |
| `MARKER_NOT_IN_CAPTION` | 没有标记落进图注或表格 |
| `OFFSET_ROUNDTRIP` | 每个句子偏移能还原句子原文 |
| `BASIS_RECORDED` | 每条 resolved 都有 `signal`/`detail` |
| `RECORD_TRACEABLE` | 列表里每条都能追到库里的 `source_index` |
| `NO_FABRICATED_METADATA` | 渲染出的每个字段值都存在于某条源记录 |
| `STYLE_CONFORMANCE` | 每条渲染结果匹配该类型的样式正则 |
| `REQUIRED_FIELDS_FLAGGED` | 缺必填字段的都在 `gaps` 里 |
| `NO_DUPLICATE_ENTRY` | 没有两条同 DOI 或完全相同的条目 |
| `DEDUP_JUSTIFIED` | 每次合并/拒绝都带信号与依据；异 DOI 合并必须是 `version` |
| `VERDICT_PRESENT` | 每条引用都有支撑度与完整性状态 |
| `UNSUPPORTED_FLAGGED` | 每个可疑引用都写进了 `uncertainty.json` |
| `UNRESOLVED_MARKED` | 未解决的引用在正文里可见为 `?`，没有静默消失 |
| `CHANGE_LOG_COMPLETE` | 每个被改动的段落都有 before/after 记录 |
| `ACTION_COVERAGE` | 案例要求的每个动作都有状态与计数 |
| `SOURCE_IDENTITY` | 每个来源都有 DOI/许可/哈希，且 DOI 不重复 |

### 9 项 warning（报告，不阻塞）

| ID | 检查 | 为什么要报 |
| --- | --- | --- |
| `UNCITED_RECORD` | 库里从未被引用的记录 | 可能是漏引，也可能是"读过的都列上" |
| `CLAIM_WITHOUT_CITATION` | 有论断、无引用、库里有可支持文献的句子 | 漏引的主要信号 |
| `YEAR_TOLERANCE` | 年份与记录差 1 的引用 | 可能是笔误，也可能引错了篇 |
| `FIELD_INFERRED` | 元数据来自引用字符串而非数据库 | 可信度天然低一档 |
| `AMBIGUOUS_CITATION` | 库里有多个候选，分不开 | 只能人来定 |
| `CITATION_GROUP_OUTLIER` | 组内某条零覆盖，而同组有高覆盖 | 常见于"挂错到上一段" |
| `SHORT_ENTRY` | 条目短到不像一条完整文献 | 缺字段的下游表现 |
| `LIBRARY_SMALL` | 库少于 3 条 | 输入可能不对 |
| `SECTION_WITHOUT_CITATIONS` | 有段落的章节一处未引 | 结构性问题 |

## `uncertainty.json` 的七类

| `kind` | 含义 | 建议动作 |
| --- | --- | --- |
| `unresolved_citation` | 库里找不到 | 核对年份/姓氏，或补文献 |
| `ambiguous_citation` | 多条候选 | 指定是哪一篇 |
| `citation_suggested_not_inserted` | 分数在 0.34–0.52 | 人工判断是否补引 |
| `citation_may_not_support_claim` | `weak` / `undetermined` / 组内离群 | 读原文确认 |
| `claim_without_citation` | 有论断、无引用 | 补引 |
| `record_missing_fields` | 缺必填字段 | 补元数据 |
| `field_inferred` | 字段来自推断 | 核对原始来源 |

`limits` 数组随每次运行写出（离线不解析 DOI、只看标题摘要、多引组丢条无法检出、
表格图注不插、PDF 段落近似）。它进产物而不是只进 README，因为读到 `undetermined`
的人需要当场知道这是为什么。

## 退出码

| 码 | 含义 |
| --- | --- |
| 0 | 有可用结果（warnings 不影响） |
| 1 | 审计有 error，`status: failed` |
| 2 | 参数错误 |
| 3 | 输入不可用（无稿件/无库/PDF 无文本层），`result.json` 仍写出并说明原因 |

## `case.json` 支持的键

```json
{
  "case_id": "demo-greemetrics-2026",
  "task": "…人类可读的任务描述…",
  "style": "gbt7714-2015",
  "actions": ["insert", "renumber", "dedup", "convert", "verify"],
  "inputs": {"manuscript": "manuscript.md", "library": "library.bib"},
  "output_contract": ["case_id", "status", "citations", "bibliography", "dedup",
                      "verification", "changes", "uncertainty"]
}
```

`style` 缺省时从 `task.md` 推断（`GB/T 7714`、`APA`、`Vancouver` 及其中文说法），
再缺省用 `gbt7714-2015`。`actions` 缺省时同样从任务文本推断，五个动作全部尝试。
`output_contract` 的每个键都会在 `RESULT_CONTRACT` 里被验证非空。


---

# 样式与字段

三套样式端到端实现：`gbt7714-2015`（顺序编码制）、`apa-7`（著者-出版年制）、
`vancouver`（数字制）。规则全部写在 `assets/styles.json` 里，渲染器 `render.py`
只负责拼装，审计按同一份规则逐条比对 —— 所以"渲染"和"检查"不会各说一套。

## 同一条文献，三种样子

```
GB/T 7714—2015
[1] CHEENPRACHA S, KARALAI C, PONGLIMANONT C, et al. Anti-HIV-1 protease activity of
    compounds from Boesenbergia pandurata[J]. Bioorganic & Medicinal Chemistry, 2006,
    14(6): 1710-1714. DOI:10.1016/j.bmc.2005.10.019.

APA 7
Cheenpracha, S., Karalai, C., Ponglimanont, C., Subhadhirasakul, S., & Tewtrakul, S.
(2006). Anti-HIV-1 protease activity of compounds from Boesenbergia pandurata.
Bioorganic & Medicinal Chemistry, 14(6), 1710-1714.
https://doi.org/10.1016/j.bmc.2005.10.019

Vancouver
1. Cheenpracha S, Karalai C, Ponglimanont C, Subhadhirasakul S, Tewtrakul S. Anti-HIV-1
   protease activity of compounds from Boesenbergia pandurata. Bioorganic & Medicinal
   Chemistry. 2006;14(6):1710-1714. doi:10.1016/j.bmc.2005.10.019.
```

差别不只是标点：作者的缩写形式、`et al.` 的门槛、卷期页码的分隔、DOI 的呈现方式、
以及正文里该用 `[1]` 还是 `(Cheenpracha et al., 2006)`。

## 规则对照

| 规则 | GB/T 7714—2015 | APA 7 | Vancouver |
| --- | --- | --- | --- |
| 正文标记 | 上标 `[1]`，多篇 `[1-3]` | `(Cheenpracha et al., 2006)` | `(1)` |
| 列表编号 | `[1]` | 无编号，字母序 | `1.` |
| 姓氏 | 全大写 `CHEENPRACHA S` | `Cheenpracha, S.` | `Cheenpracha S` |
| 名 | 首字母无点、无空格 | 首字母带点、逗号分隔 | 首字母无点无空格 |
| 作者数 | ≤3 全列，>3 列前 3 + `et al.` | ≤20 全列，>20 前 19 + `…` + 末位 | ≤6 全列，>6 前 6 + `et al.` |
| 文献类型标识 | `[J] [M] [C] [D] [R] [Z] [EB/OL]` | 无 | 无 |
| 年份位置 | 出版项中 `, 2006, 14(6): 1710-1714.` | `(2006).` 紧随作者 | `2006;14(6):1710-1714.` |
| DOI | `DOI:10.xxxx/yyyy.` | `https://doi.org/10.xxxx/yyyy` | `doi:10.xxxx/yyyy.` |

## 必填字段（按文献类型）

`styles.json` 的 `required` 段按类型列出，缺一条就进 `bibliography.gaps` 与
`uncertainty.json`，**渲染时不会用空字符串糊过去**：

| 类型 | 必填 |
| --- | --- |
| `article` | 作者、题名、期刊、年、卷、期、页码（或 DOI） |
| `book` | 作者、书名、出版地、出版社、年 |
| `incollection` / `inproceedings` | 作者、篇名、书名/会议录名、页码、出版者、年 |
| `phdthesis` | 作者、题名、学校、年 |
| `techreport` | 作者、题名、机构、报告号、年 |
| `web` | 作者（或机构）、题名、URL、访问日期 |
| `unpublished` | 作者、题名、年份、来源（预印本库） |

示例里唯一的 `record_missing_fields` 是 `ADHI 2024`（章节缺出版地与出版社）——
它照样出现在列表里，但缺口被记下来，交给人补。

## 为什么审计用正则逐条比对

`STYLE_CONFORMANCE` 对每条渲染结果跑该类型的 `audit` 正则。这不是"格式大致对"，
而是"这一条的形状必须是这个样子"：

```json
"article": "^\\[\\d+\\] [A-Z][A-Z'\\- ]+(?: [A-Z])?(?:, [A-Z][A-Z'\\- ]+(?: [A-Z])?)*(?:, et al\\.)?\\. .+\\[J\\]\\. .+, \\d{4}(?:, \\d+\\(\\d+\\))?: [0-9]+-[0-9]+\\.(?: DOI:\\S+\\.)?$"
```

写这套正则时踩到过的坑，现在都成了检查的一部分：

- `microwave‐assisted` 里的 U+2010（连字符）没归一 → 正则不匹配 → `render.clean()`
  统一替换 U+2010/U+2011 为 ASCII 连字符。
- 无卷期的章节条目是 `2024: 337-380`，不是 `2024, 337-380` → 分隔符放宽为 `[,:]`。
- 姓氏全大写后带重音（`MARTÍNEZ`）仍要匹配 `[A-Z]` 类 → 先 NFKD 归一，再判断。

## 新增一种样式

1. 在 `assets/styles.json` 里加一条：`id`、`label`、`system`（`numeric` 或
   `author_date`）、`marker`（正文标记模板）、`authors`（作者格式化规则）、`doi`、
   `bibliography_heading`、`required`（按类型）、`audit`（按类型的正则）。
2. 在 `render.py` 里加 `format_<style>()`，输入一条归一化记录和编号，输出一行。
3. 跑 `python scripts/run_all.py --style <id> --input examples/demo-case/input --out .t/s`，
   要求 `STYLE_CONFORMANCE` 与 `SHORT_ENTRY` 都过。
4. 把 `selfcheck.py` 的 `tainted style` 用例换成新样式，确认审计仍能抓到不合规条目。

`--style` 会覆盖 `case.json` 里的设定，方便同一次输入比三种样式的差异。

## 字段归一化（进渲染之前）

- 题名/期刊：解 HTML 实体（`&amp;` → `&`），剥 `<i>/<b>/<sub>/<sup>/<span>` 标签，
  合并空白。
- 页码：`1710–1714`、`1710-14`、`1710—1714` 统一为 `1710-1714`。
- DOI：去 `https://doi.org/` 前缀、去尾部句点、小写比较。
- 年份：四位数字；`in press` 之类保留原文但不参与排序。
- 作者：`Last, First` 与 `First Last` 都吃，`and` 与 `;` 都是分隔符，`et al.` 剥离。

这些都在 `library.py` 的 `clean_field` / `split_authors` / `norm_doi` / `norm_pages` 里，
是"格式转换"能对齐的前提：**先归一，再渲染**，否则每种样式的正则都要为脏数据开后门。


---

# 这份技能怎么跑起来

运行时是 `python:3.12-slim`，只用标准库，没有 `pip install`。所以复现只需要三步。

## 1. 看结果

```bash
cat examples/demo-case/output/result.json      # status / 数字 / 审计结论
open examples/demo-case/output/manuscript.revised.html   # 渲染预览（浏览器）
```

`examples/demo-case/output/` 里是**已经跑好的一份**，与重新运行的结果逐字节相同
（`src/reproduce.py` 会验证这一点，包括 .docx）。

## 2. 自己跑一遍

```bash
python scripts/run_all.py --input examples/demo-case/input \
                          --work  /tmp/work --out /tmp/out \
                          --built-at 2026-12-04T00:00:00Z
```

期望输出（一秒左右）：

```
case: demo-greemetrics-2026 | style: gbt7714-2015 | actions: convert,insert,renumber,dedup,verify
manuscript: 106 blocks, 285 sentences, 49253 chars, bibliography present
library: 41 records (bibtex)
dedup: 41 -> 39 records (2 merges, 0 reviews, 1 refusals)
citations: 60 slots (0 inserted, 2 unresolved items, 2 need review)
verify: {"citations": 84, "group_outliers": 4, "ok": 82, "needs_review": 0, "unresolved": 2,
         "supported": 4, "weak": 32, "undetermined": 48}
audit: 31 checks, 0 error, 4 warning
status: success | 12 outputs | 1.0s
```

`--built-at` 固定时间戳，否则 `result.json` 的 `built_at` 会变，逐字节比较就失败。

## 3. 验证它不是"看起来对"

```bash
python scripts/selfcheck.py --work /tmp/work --out /tmp/out --input examples/demo-case/input
# 27/27 checks passed —— 重放审计 + 19 个故意缺陷，每个都必须被指定检查抓到

python src/reproduce.py
# 11/11 rows passed —— 预算、语法、两次运行一致、示例一致、docx 可解析、基线对照

python scripts/baseline.py --work /tmp/baseline
# 朴素基线对照表：同一份输入，正则方案会静默丢掉什么
```

## 四个期望数字，以及为什么是它们

| 数字 | 含义 | 为什么不是别的 |
| --- | --- | --- |
| `41 → 39` | 两条重复被合并（同 DOI 一条、预印本 vs 正式版一条） | 41 条里确实只有这两对是同一工作；`Sheldon 2017/2017a` 同作者同年但不同题，**必须**不合并 |
| `60 slots / 84 items` | 60 处引用位置，含 84 条引用 | 一个组引三条算一个位置、三条引用 |
| `2 unresolved` | `Adhi et al., 2034`（年份差 10）与 `Prat et al.`（查无此人） | 不猜：都渲染成 `[?]` 并附建议动作 |
| `0 inserted` | 8 个候选全部只报告不插入 | 阈值 0.52，全部落在 0.34–0.52 的"报告"带；多引一篇比少引一篇更难发现 |

`4 warning` 分别是：库里有未被引用的记录、有论断无引用的句子、4 条组内离群、
有章节整节未引用。warning 不进 `status`，但都在 `qa-report.json` 里点名。

## 换一份输入

`--input` 只需要两样东西：稿件（`.md`/`.txt`/`.tex`/`.pdf`）和文献库
（`.bib`/`.ris`/`.json`/`.txt`）。样式用 `--style gbt7714-2015|apa-7|vancouver` 指定，
不给就从 `task.md` 推断，再缺省用 GB/T 7714—2015。

## 已知不可复现的部分

- 不联网：DOI 只校验形状与唯一性，不去注册机构核实存在性。
- 支持度只看标题与摘要：`undetermined` 是"判不了"，不是"可疑"。
- 多引组里少一条，正文没有痕迹，检不出来。
- 表格与图注只读，不作插入点。
- PDF 输入无版面分析，段落边界近似。

这些同时写在每次运行的 `uncertainty.json.limits` 里。
