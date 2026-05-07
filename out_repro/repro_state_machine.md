# Task Lifecycle

后台任务调度系统中,每个 task 在生命周期中会经历若干离散状态,转移由特定事件触发。理解状态机是设计幂等重试和告警规则的前提。

## 状态定义

任务从 `Pending` 状态进入系统,这是初始等待态;调度器把它取走后转为 `Scheduled`,等待 worker 拉取执行;worker 接管后状态变为 `Running`,这是占用资源最多、最值得关注的核心态。

执行结束后有三种终态:`Succeeded`(正常完成)、`Failed`(永久失败,不再重试)、`Cancelled`(用户主动取消)。其中 `Failed` 是排障重点,需在告警面板单独标注。

## 转移事件

- `Pending → Scheduled`:调度器轮询命中(每 5s 一次)
- `Scheduled → Running`:worker 心跳拉取
- `Running → Succeeded`:exit code = 0
- `Running → Failed`:exit code ≠ 0 且重试次数耗尽
- `Running → Pending`:soft-fail 触发自动重试(回到队列尾)
- 任意非终态 → `Cancelled`:用户在 UI 点击取消

## 备注

`Running` 状态长时间(> 4h)未收到心跳会触发 stuck 告警,但状态本身不变;真正的状态迁移仍由事件驱动,而不是超时时间。

![Figure 1 · state-machine](repro_state_machine/figure-1-state-machine.svg)
*Running 是资源占用最高的核心态；Failed 是需要单独告警标注的排障终态。*

