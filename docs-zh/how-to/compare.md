# 对比任务方案

做完这一步，你会得到一份 Excel 工作簿，里面把两份或多份任务方案在同一批数据上的返回结果并排放在一起。当你想在两版提示词、两个模型或两组参数之间做取舍时，就用这个功能。GenMaster 不会替你给结果打分，由你亲自阅读判断。

它接在第 4 步[先小批测试](try.md)之后、[完成其余数据](run.md)之前。你需要先准备好项目、待对比的几份方案以及 [API Key](provider.md)。如何把同一份方案改出第二版对照，见[同时保留两个版本](recipe.md#keep-two-versions-side-by-side)。

## 固定挑选一组测试行 {#choose-the-rows-once}

测试集（sample set）是保存下来的一组固定行，之后不会再变，这样每份方案都能在完全相同的样本上测试：

```bash
genmaster sample-set create review pilot --rows 8 --seed 20
```

GenMaster 会随机抽取 8 行。`--seed` 让抽样结果可以复现：在相同数据上用同一个种子，挑出来的始终是同一批行；不传 `--seed` 则是纯随机抽样。也可以用 `--percent 10` 替代 `--rows`，按比例抽取数据。

想看具体抽到了哪几行，打开命令打印目录里的 `subset.csv` 即可。

## 预览并执行 {#preview-and-run}

下面的命令把 `v1` 和 `v2` 两份方案放在一起对比。想对比几份，就依次写出几个 `--recipe`：

```console
$ genmaster sample run review --sample-set pilot --recipe v1 --recipe v2 --dry-run
❯ GenMaster.  ▶ Sample preview

  8 rows, with each of 2 recipes, would be sent to 127.0.0.1:8797. Nothing has been sent.

▤ Data
  Rows        8 rows of sample set pilot to 2 recipes (16 requests)
              then a workbook comparing v1, v2
[...]
```

> [!IMPORTANT]
> 测试集里的每一行都会发给每一份参与对比的方案。2 份方案测 8 行就是 16 次付费请求；之后正式执行全量数据时，这 8 行还会再发一次。

预览开头的摘要下面会依次列出每份方案的详细配置，核对它们是否只在你打算调整的地方有差异。如果对比的是提示词，模型和参数应当保持一致。加上 `--show-row 1` 可以直接查看第 1 行在各份方案下组装好的完整请求。

用预览打印的 Plan ID 确认执行：

```bash
genmaster run apply --id d78c5d9b1d4173d1 --yes
```

```console
✓ With 2 recipes: all 16 rows have a response.

▤ Data
  Project     review
  Sample set  pilot

▶ Run
  Recipe      v1
  Rows        ✓ completed 8
  Name        v1-sample-20261223-175948-863981
  Recipe      v2
  Rows        ✓ completed 8
  Name        v2-sample-20261223-175948-863981

▣ Files
  ~/caffeine-review/genmaster/projects/review/compare/20261223-175951/comparison.xlsx
```

各份方案会依次按顺序执行，不会同时并发。

## 查看对比工作簿 {#read-the-workbook}

`Comparison` 工作表按测试集里的每一行排成一行：最前面是你的原始列，列名写作 `source:title` 等形式；后面紧接着每份方案的回复，列名以方案名为前缀。下面这 4 行来自咖啡因文献综述示例，其中 `v1` 只要求给出结论，`v2` 则补充了明确筛选标准：

| source:title | v1:decision | v2:decision |
|---|---|---|
| Coffee and a PhD: a seven-year self-study (n = 1) | include | exclude |
| Espresso and maze performance in rats | exclude | exclude |
| A systematic review of systematic reviews | maybe | exclude |
| Thinking you had coffee | include | maybe |

先从不同方案给出不同结论的行开始看。对每一行都问自己一个问题：我会怎么判，以及提示词里的哪句话把模型引向了那个结果？如果两份方案都判错了同一行，往往说明提示词里漏掉了一条关键边界。

某份方案在某一行失败时，对应单元格会显示 `[FAILED_REQUEST]` 或 `[FAILED_VALIDATION]`。工作簿里的其他工作表分别单独保存了每份方案的完整结果。

## 对比已有的对照实验 {#compare-sample-runs-you-already-have}

如果之后又新改出一份方案，不必为前面测过的方案再花一次钱：只要在同一个测试集上单独执行新方案，再把已保存的对照实验合并生成一份新工作簿即可。这一步只读取本地文件：

```bash
genmaster sample compare review --run v1-sample-20261223-175948-863981 \
  --run v2-sample-20261223-175948-863981
```

请传入完整的执行记录名称，且这些执行必须来自同一个测试集。

## 常见问题排查 {#when-it-goes-wrong}

- **源数据被改过**：测试集绑定了抽取时的那份数据。如果之后修改了 `inputs/source.csv`，预览会被拒绝，并提示重建测试集的命令。
- **部分行执行失败**：对照实验不支持断点续跑。先解决报错原因，再重新预览并发起一次新的对照实验，里面的每一行都会重新发送。
- **用 Ctrl-C 或 `run stop` 中途停下了**：已经发出的请求会完成并保存下来；对比工作簿仍然会生成，未发送的行在里面标为 `[PENDING]`。

选定满意的方案后，就可以[用它处理全部数据](run.md)。相关命令的完整说明见 [`sample-set create`](../commands/sample.md#genmaster-sample-set-create)、[`sample run`](../commands/sample.md#genmaster-sample-run) 和 [`sample compare`](../commands/sample.md#genmaster-sample-compare)。
