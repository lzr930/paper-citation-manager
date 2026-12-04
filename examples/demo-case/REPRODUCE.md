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
