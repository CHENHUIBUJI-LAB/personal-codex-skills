---
name: reverse1999-m9a-adb
description: Use M9A's active ADB device to inspect and operate Reverse 1999 screens for workflows not covered by native M9A tasks, including 隙中仙境专长刷新. Use for guarded screenshots, taps, swipes, and step plans through the same emulator connection as M9A; not for Arknights or MAA copilot work.
---

# 重返未来 1999：M9A ADB 操作

通过 M9A 当前选择的 ADB 实例操作《重返未来：1999》。M9A 是连接参数的唯一来源；不要从另一个聊天、MAA 配置或旧截图中猜模拟器地址。

## 开始前

1. 运行 `doctor`，确认 M9A 目录、资源版本、ADB 路径、序列号、设备连接、前台包和实际截图尺寸。
2. 确认 M9A GUI 没有正在运行的任务。本 Skill 与 M9A 任务不能同时操作同一台模拟器。
3. 当前实例必须显示 `CurrentControllerName = ADB`；前台游戏必须是 `com.shenlan.m.reverse1999`。其他模拟器即使也在运行，不得使用。
4. 先截图并查看当前界面。只根据当前截图的文字、按钮和状态决定下一步，不能凭固定坐标盲点。

```powershell
D:\anaconda3\python.exe -B "<skill>\scripts\r1999_adb.py" doctor
D:\anaconda3\python.exe -B "<skill>\scripts\r1999_adb.py" shot
D:\anaconda3\python.exe -B "<skill>\scripts\r1999_adb.py" tap 960 540
```

## 操作原则

- 一次只做一个会改变界面的动作，然后等待动画并重新截图确认。不要连续提交一串没有中间验证的点击。
- 点击坐标使用截图原始像素尺寸，通常为 1920×1080；不要把聊天图片的缩放尺寸当成设备坐标。
- `tap` 和 `swipe` 默认拒绝在 1999 不在前台时执行，这是防止误点另一款游戏的保护，不要为了省一步长期使用 `--force`。
- 出现加载、广告、剧情、活动弹窗、资源不足提示或未知页面时停止，先读取画面再继续。
- 消耗付费货币、现实货币、稀有一次性资源或执行不可撤销兑换前，必须说明对象和数量并取得用户确认。
- 重复刷新或抽取必须由用户给出目标条件和最大次数；达到条件、达到次数或画面无法确认时立即停止。

其他操作命令：

```powershell
<adb-command> swipe 1500 800 500 800 --duration-ms 500
<adb-command> keyevent BACK
<adb-command> launch
<adb-command> run-plan <plan.json> --dry-run
<adb-command> run-plan <plan.json>
```

步骤计划只用于已经人工验证过一遍的稳定界面。每一步可包含 `tap`、`swipe`、`wait`、`shot`、`keyevent`、`launch`；复杂判断、OCR 结果或分支不要塞进计划，继续由 Codex 截图判断。

## 与 M9A 原生任务的分工

已经由 M9A 提供的启动、荒原、心相、作战、深眠、领奖、肉鸽和活动任务，优先在 M9A GUI 中使用原生任务，不通过 ADB 重做。只有 M9A 没有对应任务、或当前活动需要少量导航和界面操作时才使用本 Skill。1999 相关任务完成后，不要顺手启动明日方舟 MAA；两台模拟器是不同设备。

## 隙中仙境

处理“隙中仙境专长刷新”时读取 [references/xizhong-xianjing-specialties.md](references/xizhong-xianjing-specialties.md)。该流程要求先校准当前入口和专长界面，再执行刷新；不能把入口图标位置或刷新按钮位置写死在通用脚本里。

## 结束条件

交付时分别说明实际完成的界面动作、已观察到的结果、消耗的资源和未完成项。截图、按钮出现、动画结束或脚本退出码都不能单独证明刷新成功；以刷新后的目标专长和资源变化截图为准。
