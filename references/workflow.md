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
