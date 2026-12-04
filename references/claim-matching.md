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
