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
