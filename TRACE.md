# 追踪（trace）

`trace/trace.jsonl` 是**一次真实运行**的逐步记录，不是能力说明。22 步，按时间排序，
每个 `tool_call` 由 `tool_call_id` 与一个 `tool_result` 配对，每个 `artifact` 步骤指向
包内真实存在、且写入时间落在运行窗口内的文件。

生成方式：

```bash
python src/write_trace.py
```

它会真的跑一遍管线、`selfcheck.py` 与 `src/reproduce.py`，然后按实际耗时与文件 mtime
写出 trace，并把管线 stdout 存到 `results/run.log`。

## 步骤构成

| 步 | 类型 | 内容 |
| --- | --- | --- |
| 1 | `thought` | 这次运行要回答的四个问题：标记挂在哪句、编号能否扛住增删、重复是否带依据合并、每条引用能否追溯 |
| 2 | `tool_call` | `scripts/run_all.py --input … --work … --out …` |
| 3 | `tool_result` | 十步管线的完整 stdout（含 dedup / citations / verify / audit 四行数字） |
| 4–15 | `artifact` | 12 个产物各一步，带 `bytes` 与 `sha256` 前缀 |
| 16 | `tool_call` | `scripts/selfcheck.py`（重放审计 + 19 个负例） |
| 17 | `tool_result` | `27/27 checks passed` |
| 18 | `tool_call` | `src/reproduce.py`（两次重建 + 示例比对） |
| 19 | `tool_result` | 11 行 PASS/FAIL |
| 20 | `decision` | 为什么 8 个候选一个都没插入 |
| 21 | `decision` | 为什么两条引用留在 `[?]` 而不猜 |
| 22 | `observation` | 复核时应先看的数字（记录数、槽数、判定分布、审计结论、耗时） |

## 为什么有 `decision` 步

管线里最重要的三个动作是**不做**：不插入、不猜、不合并。
只记录"做了什么"的 trace 会让人以为工具的输出等于它的判断；把"没做"和理由写进 trace，
下一个人才能分清"没想到"和"想到了但决定不做"。

## 校验

- `artifact` 步的 `artifact_path` 都是包内相对路径，`timestamp` 取自文件 mtime。
- `tool_result.duration_s` 是实测墙钟时间；整段运行约 8 秒（管线 1 秒 + 自检 1 秒 +
  两次重建 6 秒）。
- `results/run.log` 是第 3 步 `tool_output` 的完整副本，供不解析 JSONL 的人直接看。

trace 与产物之间没有"手工填写"的数字：所有计数都从 `result.json` 读，所以重跑一次
trace 就会跟着变。
