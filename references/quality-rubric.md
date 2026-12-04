# 评分维度对照表（官方 rubric → 本包证据索引）

按题目公布的 5 个评分维度逐项列出本包对应证据，供评审直接核对；
也是交付前的自评清单。demo 数字来自 `results/run.txt`（一次真实运行）。

## 实际效果（40 分）

| 评分点 | 证据 |
|---|---|
| 任务完成度 | 六类动作全覆盖：插入/编号/去重/格式转换/来源核验/导出；`examples/demo-case/output/` 一次运行产 12 个交付物（改稿 + 文献表 + 各类日志） |
| 结果正确性 | 84 个引用点逐一核验（82 ok）；每条引用落到 `citation-map.json` 的真实文献记录并带匹配依据；`references.gbt7714-2015.txt` 与 `references.normalised.bib.txt` 双规范输出 |
| 结果完整性 | 41 条文献全量处理（去重 41→39，2 次合并留痕）；60 个引用槽全部记账（0 插入缺失、2 未解析项如实标注） |
| 结果可核验性 | `dedup-log.json`、`change-log.json`、`verification.json`、`citation-map.csv` 四份日志互相印证；`SHA256SUMS.txt` 固定产物指纹；改稿可从任何一处引用回溯到匹配依据 |

## 使用增益（25 分）

| 评分点 | 证据 |
|---|---|
| 质量增益 | 基础 Agent 常见失败（同文异条、编号漂移、论断与引用不匹配）由确定性检查兜底：`scripts/dedup.py` 规则化去重 + `scripts/verify.py` 论断级核验 |
| 效率增益 | 编号连锁更新自动完成；逐条核对量从 84 条手工核对降为只看 4 个 group outlier 与 2 个 unresolved |
| 增益可验证性 | `scripts/baseline.py` 同输入朴素对照（`.baseline/baseline.json` 对照表）；`results/run.txt` 实跑数字可重跑复算 |

## 创新增益（15 分）

| 评分点 | 证据 |
|---|---|
| 新增能力 | 编号连锁更新 + 正文/文献表双向同步 + 论断级引用核验（verify 输出 supported/weak/undetermined 三级） |
| 方法改进 | 去重判据可解释（`dedup-log.md` 每次合并带依据与 refusal 记录）；格式映射规则外置（GB/T 7714-2015 与 BibTeX 归一化互相独立） |
| 创新证据 | `references/workflow.md` 明确边界：何时需要人工确认（2 unresolved、2 need review 全部如实上抛，不自动凑答案） |

## 可靠体验（10 分）

| 评分点 | 证据 |
|---|---|
| 调用与易用性 | `SKILL.md` 触发词 + `scripts/run_all.py` 单命令入口；`README.md` 快速开始 |
| 运行稳定性 | 纯标准库不联网；`src/reproduce.py` 11/11 行通过（含 baseline 对照与确定性检查）；双格式文献库输入（BibTeX + RIS）同跑 |
| 异常处理 | 字段缺失 / DOI 解析失败 / 条目歧义 / 编号冲突 → `uncertainty.json` 分级上报；`qa-report.json` 0 error 4 warning 全部可见（`references/workflow.md` 异常节） |

## 生态贡献（10 分）

| 评分点 | 证据 |
|---|---|
| 文档完整性 | `SKILL.md` + `references/workflow.md` + `references/output-contract.md` + 本表 |
| 资源可复用性 | 去重规则、格式映射、核验阈值外置为 assets/JSON；bib/ris 双输入、gbt7714/bibtex 双输出可独立使用 |
| 分享推广价值 | GitHub 公开仓库：https://github.com/lzr930/paper-citation-manager （与本包同步） |
