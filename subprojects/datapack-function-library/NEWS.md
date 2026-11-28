- 移除 `dfl:dfl_enable` 函数，改用 `dfl:installed`（内容为 `return 1`）供依赖方通过 `execute store success` 检测加载状态，不再需要前置命令与额外记分板；
- 新增 `dfl:lib/get_side_entity_count/{side}` 系列函数，统计命令执行者视角 front、back、left、right、up、down 一侧的实体数量。

---

- Removed the `dfl:dfl_enable` function. Dependents now detect the datapack via `dfl:installed` (`return 1`) with `execute store success`, no longer requiring setup commands or an extra scoreboard;
- Added `dfl:lib/get_side_entity_count/{side}` functions, which count the entities on the front, back, left, right, up or down side of the executor's view.
