---
name: arknights-maa-copilot
description: Use installed MAA and MuMu to choose and run Arknights Copilot jobs, check the saved operator roster, and suggest training from job requirements. Use for MAA 抄作业、活动开荒、干员练度匹配和培养缺口分析.
---

# 明日方舟 MAA 抄作业

复用本机 MaaCore 的编队、全局干员分配、助战、导航、战斗和结算。Python 只做候选筛选、数据同步和结果汇总。正常运行直接调用脚本，不逐步指挥战斗，不反复阅读源码、开发记录或旧聊天。

## 日常流程与最低必要操作

1. 优先复用已有作业和 `MAA/data/OperBoxData.json`。脚本会打印快照时间；账号练度变化才同步。Token 失效不使旧快照自动失效，也不能把旧快照称为最新练度。
2. 有明确作业时直接执行；需要选作业时一次 `plan` 规划所需关卡。默认复用仍满足条件的已保存作业；换作业、旧方案失败或需重新搜索时加 `--refresh`。
3. 已解锁的连续关卡优先提交一个原生列表，让 MAA 自行导航、编队和结算。已确认当前活动的某段导航会失败、或只有当前关卡开放时，打开关卡后用 `--direct`。不要把某次活动的失败推成“MAA 永远不能导航/处理剧情”。
4. 正常执行只读取简洁输出并等待任务完成；需要等待时用工具的等待接口，每次最多约 60 秒。不要为了解运行状态不断截图、读取完整回调或重启进程。
5. 只有原生导航失败、未解锁剧情节点、教程或结果未确认时，才截图识别现场并用 ADB 做必要点击。点击坐标以原始截图尺寸为准。模型不替代 MAA 执行部署和技能操作。
6. 失败后先看 `[result]`、错误原因和日志末尾。超时只停止自动化，游戏可能仍在战斗；确认现场后再动作。没有具体修正或新作业时，不重复同一失败方案，不自行循环重试、补理智或改变作业要求。

## 路径和环境

- Python：本机使用 `D:\anaconda3\python.exe`；WindowsApps 的占位 Python 不可用。
- `<skill>` 是本 Skill 所在目录；工作副本在 `E:\codex\小工具\arknights-maa-copilot`，安装副本在 `C:\Users\Administrator\.codex\skills\arknights-maa-copilot`。
- MAA 自动探测，移动安装目录时用 `--maa-dir`。本机目前为 `D:\MAA`。
- ADB、地址、触控、客户端、助战和 MuMu 增强默认跟随 MAA 当前 GUI 配置；命令行覆盖只影响本次运行。MuMu 无需前台焦点，但进程须保持运行和渲染。
- 不同时运行 MAA GUI 的自动任务或另一个设备控制器。脚本的设备锁能阻止本 Skill 的重复运行器，不能阻止外部程序操作。

## 选择和执行

```powershell
D:\anaconda3\python.exe "<skill>/scripts/operbox.py" plan TL-7 TL-8 TL-9 --allow-support
D:\anaconda3\python.exe "<skill>/scripts/run_copilot.py" "<作业1.json>" "<作业2.json>" --no-start-game
D:\anaconda3\python.exe "<skill>/scripts/run_copilot.py" "<作业1.json>" "<作业2.json>" --no-start-game --raid
D:\anaconda3\python.exe "<skill>/scripts/run_copilot.py" "<当前关卡.json>" --direct
```

`plan` 使用本地 MAA 地图解析关卡代码，最多下载 `--fetch-limit` 个候选的完整详情，核对关卡和动作，过滤明确失效作业，再调用 MaaCore 原生预检。默认最多保存每关一份有培养缺口的备选到输出目录的 `closest`；不需要时加 `--no-alternatives`。不会为保存备选下载所有可用方案。

`--allow-support` 允许原生预检选择一名需借用的干员，包括自有但练度不足的情况；必须与 MAA GUI 助战设置一致。预检确认的是编队方案，好友是否有符合条件的助战仍由 MAA 在游戏中检查。原生尚不能核实的助战模组等级/潜能要求不能自动当作满足。

匹配输出分为“要求满足、存在缺口、待核实”。缺少作者要求、技能数据或未知字段都不是已满足。自动 `plan` 不选择这些待核实作业。直接指定的已有作业会显示未知项并交给 MAA 做原生预检，可用于已经实测过但作者要求不完整的方案；不能据此保证通关。标题/说明中的额外限制仍需在首次选用时阅读，不能自行推断最低练度。

执行器始终保留要求，只转换明确的数值格式并修正不可能的精英阶段组合；修正会打印出来。无法解析的要求直接报错，不删除。模组类型与 `module_level` 分开核对，未知类型不猜测。

`--no-formation` 仅用于已确认当前队伍与作业一致或教程固定队伍的场景，它同时关闭账号练度预检。

`--skip-local-precheck` 只在本地练度快照明显过期时使用：它跳过快照层面的阻断，但保留 `operbox_data_path` 和 MAA 原生编队预检，因此真正不满足要求的队伍仍会在开战前被 MAA 拒绝。

列表模式使用原生导航与结算；直跑模式追加原生 `Copilot@WaitUntilEndOfAction`。默认每关（含导航）限时 900 秒，可用 `--stage-timeout` 调整，`0` 关闭；`--timeout` 是整次队列的额外总时限。

列表模式加 `--raid` 时，每一关会向 MAA 传递原生 `is_raid`，用于连续执行同一关卡组的突袭模式。突袭成功结算是一星，脚本以 `challenge_clear` 记录；直跑模式不要加 `--raid`，应先把游戏停在对应突袭关卡界面。

正常输出只含进度、异常和逐关 `[result]`：`three_star` 才是已确认三星；`unconfirmed`、`failed`、`timeout`、`stopped`、`not_started` 保持原义。任务停止或链错误会返回非零；没有三星证据返回 3。不要把预检通过或退出战斗等同于通关。

完整回调默认写入 `MAA/debug/codex-copilot.jsonl`，每次运行替换；需要保存故障证据时用 `--log <路径>`。仅排错时用 `--verbose`，不要把完整日志常规塞入模型上下文。

## 练度和培养建议

```powershell
D:\anaconda3\python.exe "<skill>/scripts/operbox.py" match "<作业目录>"
D:\anaconda3\python.exe "<skill>/scripts/operbox.py" recommend "<实际作业目录>" "<作业目录>/closest"
```

`recommend` 合并相同技能/模组的最高目标，去除相同作业内容，分别统计作业数与独立关卡数；信息不足单独列出。排序是作业覆盖和粗略缺口，不是材料成本估算或泛用强度榜。

账号练度变化时，先在一图流导入账号数据，再运行 `operbox.py sync`。只读 Token 放 MAA 第三方服务设置或单次 `YITULIU_OPENAPI_TOKEN` 环境变量，不能写入文档或命令日志。只读 API 读取已导入数据，不执行账号导入。没有完整快照时可从游戏主界面运行 `operbox.py scan`，但截图扫描不提供完整专精/模组，不能用于自动规划。

## MAA 更新后的维护

正常运行不检查网络更新，不固定客户端版本，不复制 MAA 的地图、OCR 模板或编队算法。只使用当前安装的 DLL、资源和配置。公开 C API、GUI 配置读取和内部任务名集中在 `run_copilot.py`；模组编号映射也只有一处。

正常运行本身已经包含原生导入预检，不必每次先 check 再运行。更新后需要单独检查兼容性时，用一份真实作业执行：

```powershell
D:\anaconda3\python.exe "<skill>/scripts/run_copilot.py" "<已保存作业.json>" --direct --check
```

`--check` 加载实际 DLL/资源并提交原生任务预检，绝不连接设备、启动游戏或战斗，日志单独写入 `codex-check.jsonl`。它验证接口和数据兼容，不能证明游戏内导航或战斗仍成功。通过后，在用户当前授权的游戏任务中观察一关实际结果即可，不必重跑整版活动。

若 DLL 导出、GUI 结构、资源任务或回调改变，报告具体失败点，停止依赖该能力的操作；不删除要求、不假装成功、不自动重装/降级 MAA。仅在出现兼容错误或维护请求时查阅官方集成协议、回调协议及对应版本源码，更新集中适配点并运行 `python -B scripts/test_skill.py`。

当前适配依据为 MAA v6.21.1 的 `CopilotTask.cpp`、`MultiCopilotTaskPlugin.cpp`、`OperBoxDataConfig.cpp` 和本机资源。未来版本兼容需要实际预检，不能保证未知更新永远兼容。开发历史和旧实测结果只在排查相关问题时阅读工作副本的 `开发与使用测试记录.md`。
