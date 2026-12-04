# 工作流：九步管线与引用槽模型

一条命令背后是十个步骤，每一步都把状态写进 `--work`，所以任何一步出错都能单独看，
不必重跑整条链路。

```
intake → parse → dedup → match → cite → verify → render → export → audit → assemble
```

| 步 | 读 | 写 | 失败时 |
| --- | --- | --- | --- |
| intake | `case.json`、`task.md`、目录清单 | 样式、动作、稿件路径、文献库路径 | 找不到稿件或库 → 退出码 3，`result.json` 写明缺什么 |
| parse | 稿件 | `model.json`：块、句子、偏移、参考文献段落位置 | PDF 无文本层 → 退出码 3，不把空文档当成功 |
| dedup | 文献库 | `dedup.json`：聚类、合并/送审/拒绝及信号 | 库解析为 0 条 → 退出码 3 |
| match | `model`、记录、索引 | `proposals.json`：插入提议与打分 | 无候选不报错，只记 0 |
| cite | `model`、记录、提议 | `plan.json`：引用槽、编号、未解决项 | 标记解析失败保留原样并标 `needs_review` |
| verify | `model`、`plan`、记录 | `verification.json`：逐条判定 | 无摘要时只用标题，判 `undetermined` |
| render | `plan`、样式 | markdown / HTML / DOCX | DOCX 写失败不影响 markdown，但审计报错 |
| export | 以上全部 | 12 个产物 + 变更记录 | 缺字段写进 `gaps`，不编造 |
| audit | 渲染后的 markdown + 上面全部 | `qa-report.json` | 有 error → 退出码 1，`status: failed` |
| assemble | 全部 | `result.json` + `SHA256SUMS` | — |

`--work` 里的 `model.json` / `plan.json` / `records.json` / `dedup.json` /
`verification.json` / `proposals.json` / `unsupported.json` / `changes.json` /
`uncertainty.json` 就是审计看到的东西。`scripts/selfcheck.py` 正是只靠这些文件
重放审计，并要求结果与 `result.json` 完全一致 —— 审计必须是所见的纯函数。

## 引用槽（slot）

一个 slot 是一处**在正文里出现**的引用组，是全文一致性的最小单位：

```json
{
  "slot_id": "c001",
  "kind": "author_year",
  "block_id": "b0004",
  "sid": "b0004s01",
  "span": [249, 318],
  "absolute": [492, 561],
  "items": [
    {
      "text": "Cheenpracha et al., 2006",
      "status": "resolved",
      "record_id": "rec-0011",
      "basis": [{"signal": "surname_year",
                 "matched": ["Cheenpracha", 2006],
                 "detail": "author and year resolve to exactly one record"}],
      "reason": "unique record for this author surname and year",
      "year_tolerance": null
    }
  ],
  "records": ["rec-0011"],
  "status": "resolved",
  "inserted": false
}
```

- `kind`：`author_year` / `keyed`（`\cite{}`）/ `numeric`（`[n]`）/ `inserted`。
- `span` 是块内偏移，`absolute` 是全文偏移 —— 审计用后者验证"标记在句子内"。
- `items` 是组内每条引用，`status` 为 `resolved` / `needs_review` / `unresolved`。
- `basis[]` 是**为什么这么匹配**，`signal` + `matched` + `detail`；没有 basis 的
  resolved 会被 `BASIS_RECORDED` 拦下。
- `records` 去重后是该组的文献 id 列表，编号按它推导。

一个组里有三条引用，就有三个 item、三个判定、三条依据，但只有一个编号区间 `[1-3]`。
所以"60 个槽 / 84 条引用"并不矛盾：槽是位置，条是引用。

## 句子与偏移

段落切成句子时，缩写是最容易出错的地方：`et al.`、`Fig.`、`e.g.`、`i.e.`、`cf.`、
`vs.`、作者缩写（`J.`）、`sp.`/`spp.`（按后文是否大写判断）、doi 里的小数。
切错一句的后果不是"读起来别扭"，而是引用挂到隔壁句子 —— 所以 `OFFSET_ROUNDTRIP`
要求 `text[offset[0]:offset[1]] == sentence.text` 逐句成立。

## 正文与参考文献段落

稿件自带的参考文献段落会被**摘出**（`split_bibliography`），记下 `insert_at`（占位标题
的位置）与每条条目的编号/文本。摘出而不是删除，是因为：老编号要能映射到记录
（`number_mapping`），而新列表要写在同一个位置。重建时按 `insert_at` 插回。

## 三种输入格式的差别

- **markdown**：块级解析，`##` 标题、表格、围栏代码、图注都能识别；首选。
- **LaTeX**：`\cite{}`、`\section{}`、`\begin{}` 环境；引用按 key 解析。
- **纯文本 / PDF**：PDF 用 `pdftext.py` 解 FlateDecode 流，抽 `Tj/TJ` 文本。
  没有 `/ToUnicode` 映射时按"可读字符比例 + 噪声比例"判断有没有文本层，
  抽不出就返回 `text_layer: false` 并说明原因，而不是交一份空文档。

## 失败处理原则

1. **能继续就继续，但记录。** 解析不了的引用留原文、标 `needs_review`；缺字段写进 `gaps`。
2. **不能继续就明说。** 没有稿件、没有库、PDF 无文本层 → 退出码 3，`status: failed`，
   `reason` 写清是哪一件。
3. **绝不静默替换。** 不认识的引用不会变成 `[?]` 之外的东西，`[?]` 就是"这里需要人看"。
4. **审计失败就是失败。** 有 error 时 `status: failed`，即使文档看起来漂亮。


---

# 去重政策：什么时候合并，什么时候必须不合并

去重是这份工作里唯一"错一次就很难发现"的环节：多留一条，读者最多觉得列表冗余；
错并一条，两篇不同的文章被压成一条，引用编号指向了错误的文献，而且**没有任何一处
看起来是错的**。所以这里的默认偏向是保守 —— 拿不准就不合并，但要说清为什么。

## 信号

每条两两比较只产出可复核的信号，不产出"感觉像同一条"：

| 信号 | 计算 | 用途 |
| --- | --- | --- |
| `doi_equal` | DOI 归一后相等 | 最强的合并依据 |
| `doi_conflict` | 两边都有 DOI 且不等 | 合并的天花板，除预印本外一律否决 |
| `title_key_equal` | 题名去标点/停用词/大小写后相等 | 强证据 |
| `title_jaccard` | 内容词集合的 Jaccard | 0.75–0.85 是灰区 |
| `author_overlap` | 姓氏集合的重合比例 | 与题名交叉验证 |
| `shared_authors` | 具体重合了哪些姓氏 | 写进日志，人能看 |
| `year_delta` | 年份差 | 预印本→正式版常为 1 |
| `container_jaccard` | 期刊/会议名相似度 | 区分同名不同刊 |
| `types` | 文献类型对（`article`/`unpublished`…） | 预印本判定的输入 |

中文题名与英文题名对不上时，靠 `author_overlap` + `year_delta` + `types` 兜底；
`title_jaccard` 对中文按字切分（无空格语言不做分词），避免整句相似度虚高。

## 四类决策

| 决策 | 条件 | 结果 |
| --- | --- | --- |
| `merge` | DOI 相等；或 `title_key_equal` 且 `author_overlap ≥ 0.5`；或 `title_jaccard ≥ 0.85` 且一方是预印本 | 合成一条，`merged_from` 记来源 |
| `merge`（`kind: version`） | 题名一致、一方预印本、DOI 不同 | 正式版为 canonical，**两个 DOI 都保留** |
| `needs_review` | `title_jaccard` 0.75–0.85；或同名作者完全不重合 | 不合并，进 `dedup-log.md` 第二张表 |
| `keep_separate` | 同作者同年但题名不同（`kind: same_author_year`） | 显式拒绝，写依据 |

合并后从重复项**补空字段**（记 `filled_from_duplicates`），canonical 选字段最完整的
那条（`completeness()` 按字段加权）。补字段是允许的，`NO_FABRICATED_METADATA` 会检查
每个值都能在某条源记录里找到原值 —— 所以"补"不能变成"编"。

## 示例里的三对

### 合并：预印本与正式版

```
calvino2005preprint  ↔  calvino2006
标题相同（1.00），作者重合 1.00，年份差 1，DOI 冲突，类型 article/unpublished
→ merge, kind=version
依据：same title and authors; one record is a preprint, so the published record
      becomes canonical and both DOIs are retained
```

要点：`doi_conflict = true` 却不否决，因为 `kind: version` 是唯一允许"两个 DOI 合一条"
的情形，而且合并后两个 DOI 都留着 —— 读者要查预印本仍然查得到。

### 合并：同 DOI 的两种导出

```
adnan2020  ↔  adnan2020duplicate
DOI 相等，题名键相等，期刊重合 1.00，作者重合 0.40
→ merge, kind=identical
```

`author_overlap` 只有 0.40 是因为其中一份只列了前两位作者；DOI 相等已经是决定性证据，
作者不重合只影响"要不要送审"，不影响"是不是同一条"。

### 拒绝：同作者同年不同题

```
sheldon2017  ↔  sheldon2017a
作者重合 1.00，年份相同，但题名 Jaccard 0.30、DOI 冲突
→ keep_separate, kind=same_author_year
依据：same author surname(s) and the same year, but a different title and DOI:
      distinct works by the same author are the most expensive thing to merge by
      accident, so they stay apart
```

`The E factor 25 years on` 和 `Metrics of Green Chemistry and Sustainability` 是
Sheldon 同年的两篇不同文章。这类误合并最难发现：作者对、年份对、期刊还对，只有题名不同。
所以规则写成硬拒绝，并把它写进日志，让下一个人知道这里被看过、被判断过。

## 为什么"拒绝"也要留记录

`dedup-log.md` 有三张表：合并、送审、拒绝。拒绝表看起来是"什么都没发生"，但它证明
**这一对被检查过**。没有这张表，读者无法区分"没重复"和"没检查"。

审计的 `DEDUP_JUSTIFIED` 要求每一次合并和每一次拒绝都带 `signals` 与 `basis`，
并额外检查"两个不同 DOI 被合并时，`kind` 必须是 `version`" —— 这条规则堵住了
"用相似度把两篇不同文章并起来"的路。

## 边界

- 只在库内去重，不联网比对（离线）。
- 中文题名的相似度按字计算，不分词；同义改写的标题可能落在灰区，此时宁可送审。
- 作者姓名只按姓氏集合比较，不处理同名不同人（`Wang` 很多）；同名不同人靠题名与年份分开。
- 合并顺序影响 canonical 的选择（选最完整的那条）；同分时按输入顺序，稳定但不"最优"。


---

# 论断匹配：两条路径与三个诚实等级

"这条引用对不对"其实是两个问题：**这个标记指向哪条文献**（解析），和
**这条文献是否支撑这句话**（判定）。前者要的是准确，后者要的是诚实 —— 尤其要能说出
"判不了"，而不是把判不了的说成"没问题"。

## 路径一：文本点名了文献

`(Cheenpracha et al., 2006)`、`Lahyani et al. (2013)`、`(Smith, 2019; Wang & Li, 2020)`
属于这一类。作者已经明确说了是哪篇，所以匹配姓氏与年份就是高置信度的。

但"高置信度"不等于"直接取第一条"：

1. **精确匹配**：姓氏 + 年份唯一命中 → `resolved`，依据写 `surname_year`。
2. **组作者/机构作者**：`(ACS, 2020)`、`(IUPAC, 2019)` 这类不是人名，按期刊名或题名回退。
3. **±1 年容差**：作者写 `2018` 而库里是 `2017`/`2019` → 仍算命中，但记
   `year_tolerance`，并在审计里产生 `YEAR_TOLERANCE` 警告。年份差 10 年不在此列
   （`Adhi et al., 2034` 对 2024）—— 那不是笔误，是另一个数字。
4. **多候选**：用 `score_claim` 消歧，分差 ≥0.05 取第一，<0.05 判 `ambiguous`
   → `unresolved`，进 `AMBIGUOUS_CITATION` 警告。
5. **全不中**：`unresolved`，正文标 `[?]`，进 `uncertainty.json`。

顺序很重要。早期版本把容差分支写在组作者回退之前，导致 `candidates` 被清空后又落回
"未解析"；现在固定为 精确 → 组作者 → ±1 年 → 汇总未解析，每一步都能在 `basis` 里看到。

`(Sheldon, 2018)` 是个真实例子：库里只有 2017 的两篇，±1 容差一次引入两个候选，
靠 `score_claim` 分出 0.332 与 0.150，差 0.18 ≥0.05，取第一篇并记录容差。

## 路径二：文本没有点名

一句话有数字、有归属、有"最/首次"，但没带引用 —— 这是"可能漏引"。这里只有词法证据，
所以打分必须可解释：

```
score = 0.6 × title_coverage + 0.4 × claim_coverage
      + 0.15（作者姓氏出现在句中）
      + 0.05（年份出现在句中）
      + 0.05（期刊特征词出现在句中）
```

`coverage` 是 idf 加权覆盖率：idf 在**库内**计算，所以 `green` 权重很低、
`chalcone` 权重很高。没有 idf，一个绿化学语料里每条文献都能匹配每一句话。

### 什么时候才考虑插入

先过"这句话到底该不该有引用"这一关，四条排除：

- `NON_CLAIM_SECTIONS`：基金、利益冲突、作者贡献、致谢、补充材料、数据可用性 —— 关于
  论文本身，不关于领域。
- `OWN_WORK`：`we`、`our`、`this study`、`in this review` —— 作者在说自己的工作。
- `OWN_PROCEDURE`：`was selected/calculated/performed/carried out…` —— 作者在叙述自己
  的方法。**这条规则是被一次误插逼出来的**：句子 "the corresponding green chemistry
  metrics were calculated for the benchmark reaction" 曾匹配到 `MARTÍNEZ 2022`（一篇
  绿化学度量综述），分数不低，但那是作者自述方法，引一篇综述就是伪造归属。
- 已经在别的槽里引用过的句子不重复插入。

### 两个阈值

| 分数 | 决策 | 后果 |
| --- | --- | --- |
| ≥ 0.52 | `accept` | 插入标记，进 `plan.inserted` |
| 0.34–0.52 | `review` | 不插入，进 `uncertainty.json` 的 `citation_suggested_not_inserted` |
| < 0.34 | `reject` | 不插入，也不报告（噪音） |

示例里 8 个候选全部落在 `review` 带：**0 插入**。这不是失败，是设计 ——
"帮作者多引一篇不相关的文献"比"少引一篇"更难被发现，也更难撤回。`--no-insert`
可以把 accept 也降级为 review，用于"只报告不改稿"的场景。

插入位置在**句末标点之前**，且必须在承载论断的那句里；`MARKER_IN_CLAIM_SENTENCE`
与 `MARKER_NOT_IN_CAPTION` 会拦下"挂到段落末尾"和"挂进图注"两种常见错法。

## 路径三（判定）：这条文献是否支撑这句话

对每条已解析的引用，分别对**句子**和**段落**计算标题/摘要覆盖率，取较大者：

| 判定 | 条件 | 含义 |
| --- | --- | --- |
| `supported` | 句级覆盖 ≥0.5 | 词面上确实在讲同一件事 |
| `weak` | 句级 ≥0.2，或段级 ≥0.45 | 相关，但证据不足 |
| `undetermined` | 其余 | **判不了**，不是"有问题" |

`undetermined` 会带 `no_lexical_support` 理由，措辞刻意写明"with title-level metadata
this cannot be adjudicated"。把它读成"可疑"是误读，所以理由要写清楚。

### 组内离群

一句话引了三条，其中两条与句子高度重合、第三条一个词都不重合 —— 这通常意味着第三条
挂错了位置（多半是上一段的内容）。规则：同组内某条覆盖为 0 而组内最高 ≥0.3
→ 标 `group_outlier`，产生 `CITATION_GROUP_OUTLIER` 警告，并写进 `uncertainty.json`。

它是警告不是错误：有可能作者引的是一篇"背景性"文献，词面本来就不重合。所以交给人看，
不自动改。

示例里 4 条组内离群，比如 `Godara and Tripathi, 2024` 在
"In recent years, numerous strategies have been proposed to improve the sustainability
of…" 这句里零覆盖，而同句另一条命中 0.51。

## 三种"不确定"的区别

| 情形 | 记法 | 该谁处理 |
| --- | --- | --- |
| 库里没有这条文献 | `unresolved` + `[?]` | 作者：是不是写错了年份/姓氏 |
| 库里有，但有多条候选 | `unresolved` + `ambiguous_citation` | 作者：到底引哪篇 |
| 有唯一候选，但词面对不上 | `undetermined` + `no_lexical_support` | 编辑：可能只是摘要没覆盖，也可能挂错了 |

三者都不自动"修好"。把不确定变成确定的代价，通常高于把它标出来。
