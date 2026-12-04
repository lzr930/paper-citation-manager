---
name: paper-citation-manager
description: >-
  参考文献与引用管理：把一个稿件和一份文献库变成"引用挂得对、编号编得顺、重复收得净、条目对得上"的成品。
  当任务涉及 引用插入/定位、编号更新与交叉引用重排（顺序编码制或著者-出版年制）、文献去重与条目归并、
  格式转换与字段补齐（BibTeX / RIS / CSL-JSON / CNKI 导出 / 纯文本列表 → GB/T 7714—2015、APA 7、Vancouver）、
  引用真实性核验与"论断—文献"一致性检查 时使用。也用于批量校对已有参考文献表、生成可逐条追溯的
  citation map / dedup log / verification report。
  Use when a manuscript and a reference library must be reconciled: inserting citations at the
  sentence that carries the claim, renumbering after insert/delete/reorder, merging duplicate
  records (Chinese/English titles, preprint vs published version, exports from different
  databases), converting between BibTeX/RIS/CSL-JSON and GB/T 7714—2015, APA 7 or Vancouver,
  and verifying that every citation exists, is accurate, and actually supports its claim.
license: MIT
---

# 参考文献与引用管理

这个技能处理的事情只有一件：**让正文里的每个引用标记、文末的每条条目、以及它们背后
那条真实存在的文献，三者互相对得上**，并且在插入、删除、调序、换格式之后仍然对得上。

它不写论文，不改观点，不替作者判断"这条文献该不该引"。需要判断的地方它会说出来，
并且留下依据，而不是悄悄猜一个。

## 何时使用

- 稿件里的引用是 `(Author, Year)`，但目标期刊要顺序编码制 `[1]`，需要全部转换并重排编号。
- 文献库是从三个数据库导出的，题名有中文有英文，还有预印本和正式版，需要合并去重。
- 稿件改过几轮，插了几条、删了几条，文末列表和正文编号已经不同步。
- 需要核对"这条引用是不是真的存在""这条文献是否支撑这句话"。
- 需要一份能交给合作者或编辑的变更记录：哪一句改了、改成了什么、为什么。

## 何时不要用

- 需要**生成**文献综述或替作者挑选文献 —— 这里只做管理与核验。
- 需要联网核对 DOI 是否在注册机构存在 —— 本技能离线运行，只校验 DOI 的形状与唯一性，
  不声称它"存在"。这一点写在 `uncertainty.json` 的 `limits` 里，不隐藏。
- 需要排版整篇论文（字体、页边距、期刊模板）—— 只输出稿件正文与参考文献，版式交给排版工具。

## 一条命令

```bash
python scripts/run_all.py --input /input --work /app/work --out /app/output
```

`/input` 里放 `case.json`、`task.md`、稿件（`manuscript.md|txt|tex|pdf`）、文献库
（`library.bib|ris|json|txt`）。样式与动作从 `case.json` 读；读不到就从 `task.md` 推断；
仍然读不到，默认 GB/T 7714—2015，并把推断依据写进 `result.json`。

退出码：`0` 可用结果 / `1` 审计出 error / `2` 参数错 / `3` 输入不可用（此时
`result.json` 仍然写出，`status: failed`，并说明缺什么）。

## 产出

`/app/output` 下 12 个产物，外加 `result.json`、`qa-report.json`、`SHA256SUMS`：

| 文件 | 作用 |
| --- | --- |
| `manuscript.revised.md` | 改写后的稿件，标记已换成目标样式 |
| `manuscript.revised.docx` | 同一份内容的 Word 版本（上标是真的上标；示例副本以 `.txt` 后缀随包过资源白名单，运行时仍为本名） |
| `manuscript.revised.html` | 自查用的渲染预览，双击就能看 |
| `references.<style>.txt` | 文末参考文献表，按目标样式逐条渲染 |
| `references.normalised.bib` | 归一化后的 BibTeX，字段已补齐、重复已合并 |
| `citation-map.csv` / `.json` | 每条引用：编号、文献、句子、定位、依据、支持度 |
| `dedup-log.json` / `.md` | 每次合并、送审、拒绝，各带信号与理由 |
| `verification.json` | 逐条核验：状态、支持度、证据词、理由 |
| `change-log.json` | 每个被改动的段落：改前/改后哈希，逐标记 before/after |
| `uncertainty.json` | 需要人决定的事，按类归并，附建议动作 |

字段级的契约见 `references/output-contract.md`。

## 五个动作，各自的边界

| 动作 | 做法 | 阈值/边界 |
| --- | --- | --- |
| 插入 | 只在"有论断、无引用"的句子上提议；句末标点之前落点 | 相似度 ≥0.52 才插入，0.34–0.52 只报告；作者自述方法句（"was calculated/selected"）不插 |
| 编号 | 每次从渲染后的首次出现顺序**推导**，不存储 | 插入/删除后自动重排；正文与列表同一次遍历产出 |
| 去重 | 同 DOI / 同题名且作者重合 ≥0.5 / 题名 ≥0.85 且一方是预印本 | 0.75–0.85 或同名作者不重合 → 送审；同作者同年不同题 → 显式拒绝 |
| 转换 | 三套样式端到端渲染，字段按样式补齐 | 每种样式自带正则，审计逐条比对；缺字段标记，不编造 |
| 核验 | 标题/摘要词表重叠打分，句级与段级分别算 | ≥0.5 supported、≥0.2 weak、其余 undetermined（"无法判定"≠"可疑"） |

## 三层自证

结论不是"我说它对"，是三层可运行的证据：

```bash
python scripts/run_all.py ...        # 31 项审计：22 error + 9 warning，读渲染后的文本
python scripts/selfcheck.py ...      # 27 项：重放审计 + 19 个故意制造的缺陷，逐个必须被抓到
python src/reproduce.py              # 11 项：预算、语法、两次运行逐字节相同、示例可复现、docx 可解析
```

`selfcheck.py` 的 19 个缺陷包括：跳号、标记越界、标记挪进图注、丢句、伪造 DOI、
重复条目、无依据的 resolved、偏移错一位、无依据的合并、缺判定、隐藏缺字段、样式不合规。
每一个都必须被**指定的那一项检查**抓到，抓不到就算失败。

## 已知边界（写在 `uncertainty.json.limits`，也写在这里）

- 支持度只看标题与摘要，没有全文；`undetermined` 是"判不了"，不是"有问题"。
- 多引组里少一条，正文看不出痕迹；只能检出整句无引用的情况。
- 离线，不解析 DOI、不联网核对元数据。
- 表格与图注只读，不作为插入点。
- PDF 输入不做版面分析，段落边界是近似的。

## 目录

```
scripts/     管线（14 个模块，纯标准库）
src/         包级自检（reproduce.py、write_trace.py）
assets/      styles.json：三套样式的规则与审计正则
references/  设计理由与政策（workflow.md：工作流+去重+匹配；output-contract.md：样式+契约+复现）
examples/    一个真实案例：39 条真实文献、一份真实综述、注入 12 处缺陷
```

`references/output-contract.md` 末节的「复现」给出复现步骤与期望数字。
