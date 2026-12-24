# 个人技能库

这是个人 Codex 技能的维护仓库。仓库只保存可复用的说明、脚本和小型示例。所有电脑都从同一个 GitHub 私有仓库检出；本机安装、旧 OneDrive 工具库、其他项目中的副本都不再作为源码更新入口。OneDrive 和中国移动云盘仍用于原有的素材、交付和对话交接。

## 技能目录

| 分类 | 技能 | 用途或依赖 |
| --- | --- | --- |
| 学术与写作 | [`chinese-original-writing`](.agents/skills/academic/chinese-original-writing/SKILL.md) | 用用户的笔记、数据和来源完成中文构思、归因与修订；可按明确请求运行本地 AIGC 风险代理，但不做检测规避。 |
| 学术与写作 | [`remote-cluster-workflow`](.agents/skills/academic/remote-cluster-workflow/SKILL.md) | SSH 和集群任务；连接配置、密钥与权限各机独立。 |
| 学术与写作 | [`aigc-multi-detector`](.agents/skills/academic/aigc-multi-detector/SKILL.md) | 对比第三方检测结果；必须确认允许把该稿件发给相应站点。 |
| 学术与写作 | [`artifact-template-prepare-report-ppt`](.agents/skills/academic/artifact-template-prepare-report-ppt/SKILL.md) | 按个人汇报模板制作科研 PPT、可编辑示意图和组会讲稿；真实汇报稿不入库。 |
| 摄影 | [`kimdrop-photo-review`](.agents/skills/photography/kimdrop-photo-review/SKILL.md) | Edge 连接 iPhone 的 KimDrop，筛选临时截图并勾选供复核；可用 Pillow 生成缩略图索引。 |
| 摄影 | [`photo-color-grading`](.agents/skills/photography/photo-color-grading/SKILL.md) | 静态照片局部调色、原尺寸交付和个人审美案例迭代；Windows 无损导出依赖 PowerShell 7 与 ExifTool，素材不入库。 |
| 摄影 | [`video-color-grading`](.agents/skills/photography/video-color-grading/SKILL.md) | 相机原片逐镜精调、镜头匹配和动态验收，交付电影感 Rec.709；LUT、模型和媒体不入库。 |
| 摄影 | [`fduc-mobile-cloud`](.agents/skills/photography/fduc-mobile-cloud/SKILL.md) | FDUC 摄制组异地收片和双盘交付；依赖已登录的 Windows 客户端及群权限。 |
| 摄影 | [`photo-study-handbook`](.agents/skills/photography/photo-study-handbook/SKILL.md) | 将作品拆解为构图、机位、布光、配色与复拍练习手册。 |
| 摄影 | [`photography-tutorial-digest`](.agents/skills/photography/photography-tutorial-digest/SKILL.md) | 精读摄影与视频调色图文、视频教程，整理成带示意图、步骤对照与练习的离线单页。 |
| 摄影 | [`xhs-photo-topics`](.agents/skills/photography/xhs-photo-topics/SKILL.md) | 为小红书照片拟三个备选标题、选站内话题并发布，也可为旧帖补话题。 |
| 音视频 | [`staff-to-audio`](.agents/skills/media/staff-to-audio/SKILL.md) | 五线谱、简谱和结构化乐谱转经过校验的 WAV 与 MIDI。 |
| 音视频 | [`choir-part-practice-audio`](.agents/skills/media/choir-part-practice-audio/SKILL.md) | 分声部五线谱转练习音频；两份必需音色资产单独配置。 |
| 音视频 | [`english-video-zh-subtitles`](.agents/skills/media/english-video-zh-subtitles/SKILL.md) | 整段英文识别、中文翻译、SRT 和压制验收。 |
| 效率工具 | [`onedrive-handoff`](.agents/skills/productivity/onedrive-handoff/SKILL.md) | 用 OneDrive 交接对话任务和少量附件，不用它同步技能源码。 |
| 效率工具 | [`apple-icloud-calendar`](.agents/skills/productivity/apple-icloud-calendar/SKILL.md) | iCloud 日历写入、校正、农历生日与行程核查；凭据留在本机环境变量。 |
| 效率工具 | [`arknights-maa-copilot`](.agents/skills/productivity/arknights-maa-copilot/SKILL.md) | 结合干员练度筛选作业并用 MAA 执行明日方舟活动关卡。 |
| 效率工具 | [`cn-platform-search`](.agents/skills/productivity/cn-platform-search/SKILL.md) | 检索国内平台原帖、评论、商品评价和用户经验。 |
| 效率工具 | [`reverse1999-m9a-adb`](.agents/skills/productivity/reverse1999-m9a-adb/SKILL.md) | 复用 M9A 活动 ADB 实例，为重返未来 1999 提供受控界面操作。 |
| 效率工具 | [`wechat-to-outlook`](.agents/skills/productivity/wechat-to-outlook/SKILL.md) | 从微信截图或文本提取日程并写入 Outlook。 |
| 生活 | [`clothing-fit-advisor`](.agents/skills/lifestyle/clothing-fit-advisor/SKILL.md) | 量体、服装选码及面料判断；量体档案单独保管。 |

本机现有的第三方 `humanizer-zh` 不入库，仍按原来源及许可单独安装。Codex `.system` 技能、插件技能及其他项目内的第三方依赖也不纳入。暂未找到独立的生信分析、论文阅读或 Lightroom 等专用技能；以后按实际需求新增，不为分类预建空白条目。

## 换电脑或模型

1. 用有权限的 GitHub 账号，将 `CHENHUIBUJI-LAB/personal-codex-skills` 克隆至**不在 OneDrive 内**的本地目录。本机为 `D:\codex\个人技能库`，其他电脑不要求同盘符。
2. 维护时用该检出目录作为 Codex 项目。使用时可在这里调用 `$技能名`；在其他项目开会话，或其他模型不会自动发现技能时，明确给它检出目录、目标 `SKILL.md` 和素材目录，请它读取正文及本次所需的相对引用。遇到全局和项目同名技能，优先使用**当前 Git 检出**里的版本。确需库外自动发现时，可以在核对本机独有改动后刷新已安装副本，不直接改副本。
3. 合唱技能的两个音色文件从已有可信本机副本另行配置，见该技能的资产提示；不要用替代音色冒充既有音色。集群 profile、量体档案、LUT 与云盘登录分别在执行设备上准备。GitHub 或插件能读到说明，不表示该模型能访问电脑的媒体文件、软件和登录状态。

首次推送完成后，在另一台电脑的项目父目录执行：

```powershell
git clone https://github.com/CHENHUIBUJI-LAB/personal-codex-skills.git "个人技能库"
```

可直接发给另一台电脑的模型：

````markdown
# 目标
使用或维护我的私有仓库 `CHENHUIBUJI-LAB/personal-codex-skills` 中的技能。

## 规则
1. 找到仓库的本机 Git 检出目录，没有就克隆到 OneDrive 之外。先读 `AGENTS.md` 和 `README.md`。确认工作树状态及 Git 版本，不用全局同名副本或旧云盘副本代替。
2. 按 README 找到对应 `SKILL.md`，读完再按需打开参考文件。我要做的事是：【填写任务；同时提供素材目录，或说明要新增/更新哪个技能】。
3. 仅在我要求维护时改仓库。维护前更新至远端基线；有未提交改动、分叉或冲突时保留两边，不强推。验证后提交；我要求同步时推送。

## 输出
说明使用的技能和提交版本；如有维护，说明更改、验证结果及是否已推送。
````

## 多台电脑轮流维护

- **改之前先接上远端。** 在仓库根运行 `git status --short --branch`，确认当前分支和工作树；在干净的 `main` 上运行 `git pull --ff-only`。发现未提交改动先核实归属，不能丢弃；快进失败表示应先查看双方历史。
- **只提交相关源码。** 新技能放 `.agents/skills/<分类>/<小写短横线名>/SKILL.md`，且技能名在各分类间唯一；更新上表。读目录内参考及资源，检查 frontmatter、相对链接及受影响行为，只暂存本次文件。素材、任务输出、账号密钥、私有主机配置、未发表数据和个人档案放在仓库外。
- **跨机交接以提交为准。** 小修改可在 `main` 提交；较大或未完成改动用单独分支。用户要求跨机同步时，以普通 `git push` 发布并确认远端提交；在另一台拉取后核对提交号。推送被拒就先 `git fetch`、检查并合并双方改动，验证后再推送；不强推，不用整份旧副本覆盖。回退以新提交为准，不改写共享历史。
- 首次发现任一台机器的同名旧技能里有独有改动时，比较完整目录并合并有证据的内容，不能只看修改时间。OneDrive 的 `图片/摄影技能工具库` 仅保留为历史底稿，不承担后续维护。
