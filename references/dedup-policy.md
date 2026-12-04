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
