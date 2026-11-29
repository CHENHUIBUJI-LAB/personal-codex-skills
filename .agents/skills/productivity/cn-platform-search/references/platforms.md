# 平台检索与小红书接入

## 入口选择

| 平台 | 优先材料与实际入口 | 容易误判的地方 |
| --- | --- | --- |
| 小红书 | 登录后的站内搜索或已连接的 xiaohongshu-mcp；对照综合和最新 | `site:` 仅补线索，通常覆盖不全；评论可能折叠或未加载 |
| 贴吧 | 站内搜索＋`tieba.baidu.com` 域名检索，打开相关楼层 | 主楼、引用、回复属于不同说话者；不能只读搜索标题 |
| 知乎 | `zhihu.com` 发现问题/回答，再读具体回答及评论 | 问题页、单个回答、文章不可混淆；回答可能随时间编辑 |
| B站 | 站内搜索、视频正文/字幕、评论 | 标题和封面不能证明做过某项测试；热门评论不代表全部 |
| 微博、豆瓣 | 站内搜索结合域名检索 | 转发、原发和评论分开；小组可能不公开 |
| NGA、V2EX、Chiphell | 主题及具体回复；NGA 从 `bbs.nga.cn` 等实际结果进入 | 多域名或分页可能是同一主题，不算独立来源 |
| 色影无忌、蜂鸟 | 器材主题、器材点评和样片；查品牌＋完整型号 | 可能命中别的型号或旧代；无忌长帖常倒序、混有引用和新旧回复 |
| 淘宝 | 已登录商品页的买家评价、追评、问大家 | 三类材料与商家宣传分开；核对规格变体、筛选和可见范围 |
| 闲鱼 | 已登录搜索及具体挂牌描述 | 区分整机、配件、求购和引流价；挂牌不等于成交，重复上架不是多个样本 |

入口受限时先用公开搜索找具体原帖，再尝试原链接。网页工具读不到不等于平台没有内容。结果返回站外域名、推荐页或型号不符时排除，不凑数量。

## 辅助脚本

`scripts/cn_search.py` 使用 Python 3.9+ 标准库。选择当前可用解释器，不为此修改 PATH 或安装依赖；Windows 使用 `-X utf8`。以下脚本路径执行时换成技能目录下的绝对路径。

```text
python -X utf8 scripts/cn_search.py links "唯卓仕20 2.8 镀膜" --platform xhs --platform xitek
python -X utf8 scripts/cn_search.py xhs health
python -X utf8 scripts/cn_search.py xhs status
python -X utf8 scripts/cn_search.py xhs login --output <临时目录中的新PNG路径>
python -X utf8 scripts/cn_search.py xhs search "唯卓仕20 镀膜" --sort 最新
python -X utf8 scripts/cn_search.py xhs detail --url <取得的完整原帖URL> --comments 20 --replies
```

`links` 必须选择平台，避免默认散发无关查询。键为 `xhs tieba zhihu bilibili weibo douban nga v2ex chiphell xitek fengniao taobao xianyu`。输出包含域名、搜索词、`site_query` 和部分候选站内链接；**不执行网络检索**。优先把域名和搜索词交给现有搜索工具；模板失效时用平台首页 UI，不猜新接口。

## 小红书：完成登录再读材料

上游为 [xpzouying/xiaohongshu-mcp](https://github.com/xpzouying/xiaohongshu-mcp)。这是可选依赖，安装本技能不等于安装该服务。已有 MCP 时优先用其实际 schema；HTTP 适配器用于已部署但未直接暴露 MCP 工具的本机服务。

默认地址 `http://127.0.0.1:18060`，`CN_SEARCH_XHS_URL` 可改成本机其他端口；如服务启用鉴权，从 `CN_SEARCH_XHS_TOKEN` 读取，不在命令行或回复中打印令牌。脚本仅连接本机 HTTP，拒绝重定向。命令只读取资料、检查服务或生成登录二维码。

1. `health` 确认服务身份和版本，**不判断账号是否登录**。会话首次使用时用 `status` 检查登录。
2. 未登录时调用一次 `login --output`，显示返回的二维码图像。文件只说明二维码已生成；用户扫码后再次 `status` 才能确认登录。不要连续生成二维码使前一个失效。使用临时目录、新文件名，登录完成或过期后清理本次二维码。
3. `search` 支持 `--sort 综合/最新/最多点赞/最多评论/最多收藏`。结果只包含该次接口返回，不保证遍历全部笔记。空结果会补查登录，避免把失效登录误报为没有帖子。
4. `detail --url` 解析完整原帖中的 id 与 `xsec_token`；也可使用同条搜索结果的 `--feed-id`、`--xsec-token`。`xhslink.com` 短链接先在现有浏览器打开取得完整地址，脚本不猜 id 或令牌。缺访问参数时用搜索重新定位原帖。
5. `--comments` 指父评论加载目标，默认 20；`--replies` 才展开楼中楼。上游可能提前终止或超过目标一小批，不能把请求上限当成实际读到的条数，更不能称为全部评论。图片、视频按任务需要另读。

错误分层解释：`NETWORK_BLOCKED` 是执行环境限制；`SERVICE_UNAVAILABLE` 是未连通；`REQUEST_TIMEOUT` 是未及时返回；`API_NOT_FOUND` 提示版本/路由不匹配；`SERVICE_AUTH_REQUIRED` 是本机服务鉴权；`LOGIN_REQUIRED` 才是账号未登录；`RATE_LIMITED` 停止本轮高频请求。上游错误保留 HTTP 状态和错误代码，不转储可能含会话信息的正文。这些错误都不等于零条相关帖子。

### 部署与版本

用户要求安装、接入或任务已包含部署时，读取[官方 Releases](https://github.com/xpzouying/xiaohongshu-mcp/releases)，选匹配架构的发行版并核对官方 digest；不从第三方聚合站复制安装命令。运行目录与账号状态放技能之外。先查该版本 `-h`，绑定本机回环地址；Windows 后台进程用隐藏窗口，复用已运行实例。

核对版本为 **v2.5.5，2026-10-22 读取官方源码**。该版启动时准备其浏览器，首次运行可能下载浏览器；应说明这一实际依赖。无需另加开机自启。浏览器与该服务的 Cookie 不互通，首次扫码由用户完成。

接口依据：[路由](https://github.com/xpzouying/xiaohongshu-mcp/blob/v2.5.5/routes.go)、[请求和错误结构](https://github.com/xpzouying/xiaohongshu-mcp/blob/v2.5.5/types.go)、[登录与二维码](https://github.com/xpzouying/xiaohongshu-mcp/blob/v2.5.5/service.go)、[搜索筛选](https://github.com/xpzouying/xiaohongshu-mcp/blob/v2.5.5/xiaohongshu/search.go)。字段变化时先核对上游；本机协议测试不代表真实账号检索已通过。

修改适配器后运行 `python -B -X utf8 tests/test_cn_search.py -v`。测试仅使用本机临时 HTTP 服务，覆盖登录与空结果、二维码、链接、排序和失败语义；需要执行环境允许回环连接。普通检索不必运行测试。

## 浏览器交接与批量采集

按当前工具文档查看实际连接的浏览器。只显示内置浏览器时，不声称可以沿用日常 Chrome。需要用户操作时显示页面并使用工具的交接能力；保留本次查询，完成后验证页面状态。

[MediaCrawler](https://github.com/NanmiCoder/MediaCrawler) 是小红书、贴吧、知乎、B站、微博等多平台的独立采集项目，作为明确需要批量数据时的候选。本技能未封装或安装它；接入前核对当前平台范围、依赖和使用条件。普通查口碑不必先搭采集环境，也不能将它列作已接通的淘宝、闲鱼工具。
