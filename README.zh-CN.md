# cutoffcheck

特征工程的时间截面防泄漏检查小库。

[English](README.md)

为某个决策时点 `cutoff` 计算的特征，只能使用在该时点**已经可获得**的信息。
事件时间不等于可获得时间：一场比赛在截面前开球、截面后才结束，
它在截面时点就是不可知的。按日历日期过滤（`match_date < prediction_date`）
恰好会这样泄漏——同一周末早场的结果，在你的截面之后才产生。

cutoffcheck 提供四个零依赖小工具，帮你执行这条纪律，
更重要的是**证明**你的特征构建代码真的遵守它。

## 安装

```bash
pip install cutoffcheck   # Python >= 3.10，无必需依赖
```

## 1. 可获得时间断言

```python
from cutoffcheck import assert_available_before

assert_available_before(records, cutoff="2026-08-14T11:30:00Z")
# 也支持逐行截面：
assert_available_before(features, cutoff="cutoff", available_col="max_source_time")
```

无时区的 naive 时间直接报错——猜时区正是泄漏 bug 的来源。
恰好等于截面视为可知，允许通过。

## 2. max_source 血缘追踪

每个聚合特征记录所用源记录的最晚可获得时间，再按这些戳批量审计整个特征矩阵：

```python
from cutoffcheck import SourceTracker, assert_lineage

tracker = SourceTracker()
for match in window:
    tracker.observe(match["available_time"])
row = {"goals_last_5": total, "max_source_time": tracker.max_source_time, "cutoff": cutoff}

assert_lineage(feature_rows)  # 任一戳晚于其截面即报错
```

空窗口戳为 `None` 并通过：没有源，就没有泄漏。

## 3. 反事实不变性测试

断言检查的是你记录的时间戳；反事实测试检查的是你真正跑的代码：
篡改截面时不可知的一切信息，重跑构建，要求特征逐字段不变。
再配正向控制——篡改可知的过去，要求输出**必须**变化——
这样返回常数的构建器也蒙混不过关。

```python
from cutoffcheck import assert_counterfactual

assert_counterfactual(
    build_features, data,
    mutate_after=scramble_future_results,   # 不许动特征
    mutate_before=scramble_past_results,    # 必须动特征
)
```

可运行示例见 [`examples/synthetic_football.py`](examples/synthetic_football.py)：
虚构球队复现「同周末早场泄漏」陷阱，按日期过滤的构建器被当场抓住，
按可获得时间过滤的通过。

## 4. 时区转换审计

本地时间（开球时间、观测时间）转错——忽略夏令时、猜时区、日期错位——
会悄悄把记录挪过截面。审计把危险情况报出来，绝不替你猜：

```python
from cutoffcheck import audit_timezones, to_utc

report = audit_timezones(kickoff_strings, "Europe/London")
print(report.summary())   # 夏令时重叠、夏令时空缺、跨 UTC 日期
utc = to_utc("2026-08-15 12:30", "Europe/London")  # 重叠/空缺时报错
```

## 命令行

```bash
cutoffcheck audit features.csv --available-col max_source_time --cutoff-col cutoff
# OK: 2280 rows checked, none available after cutoff（退出码 0；有违规为 1）
```

## 它证明不了什么

cutoffcheck 检查的是时间可用性纪律，不能证明数据集无泄漏：
如果你的 `available_time` 本身记错了，断言只会忠实地检查错误数字。
请诚实记录可获得时间（这条信息到底何时才可知？），保留血缘戳，
让反事实测试抓住时间戳漏掉的东西。

## 许可证

MIT
