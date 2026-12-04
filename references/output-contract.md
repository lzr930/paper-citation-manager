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
| `manuscript.revised.docx` | 同一份 segment 列表直写 OOXML，上标是真上标 |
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

外加 `result.json`、`qa-report.json`、`SHA256SUMS`。`SHA256SUMS` 覆盖全部文本产物 ——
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
