#!/usr/bin/env python3
"""国内平台检索入口与本机小红书读取工具；不内置平台账号或采集服务。"""

import argparse
import base64
import binascii
import json
import os
from pathlib import Path
import re
import socket
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


# 这些地址是导航候选；实际可读性由搜索工具或浏览器确认。
PLATFORMS = {
    "xhs": ("小红书", "xiaohongshu.com", "https://www.xiaohongshu.com/search_result?keyword={q}"),
    "tieba": ("贴吧", "tieba.baidu.com", "https://tieba.baidu.com/f/search/res?ie=utf-8&qw={q}"),
    "zhihu": ("知乎", "zhihu.com", "https://www.zhihu.com/search?type=content&q={q}"),
    "bilibili": ("B站", "bilibili.com", "https://search.bilibili.com/all?keyword={q}"),
    "weibo": ("微博", "weibo.com", "https://s.weibo.com/weibo?q={q}"),
    "douban": ("豆瓣", "douban.com", None),
    "nga": ("NGA", "nga.cn", None),
    "v2ex": ("V2EX", "v2ex.com", None),
    "chiphell": ("Chiphell", "chiphell.com", None),
    "xitek": ("色影无忌", "forum.xitek.com", None),
    "fengniao": ("蜂鸟", "bbs.fengniao.com", None),
    "taobao": ("淘宝", "taobao.com", "https://s.taobao.com/search?q={q}"),
    "xianyu": ("闲鱼", "goofish.com", "https://www.goofish.com/search?q={q}"),
}
SORTS = ("综合", "最新", "最多点赞", "最多评论", "最多收藏")


class SearchError(Exception):
    def __init__(self, code, message, exit_code=2, **details):
        super().__init__(message)
        self.code, self.exit_code, self.details = code, exit_code, details

    def result(self):
        return {"success": False, "error": self.code, "message": str(self), **self.details}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        raise SearchError("SERVICE_REDIRECT", "本机服务重定向；请核对地址，不转发鉴权信息")


def nonempty(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("输入不能为空")
    return value.strip()


def comment_limit(value):
    number = int(value)
    if not 1 <= number <= 200:
        raise argparse.ArgumentTypeError("父评论加载目标须在 1 到 200 之间")
    return number


def links(keyword, platforms):
    items = []
    for key in dict.fromkeys(platforms):
        label, domain, template = PLATFORMS[key]
        items.append({"platform": key, "name": label, "query": keyword, "domains": [domain],
                      "site_query": "site:{} {}".format(domain, keyword),
                      "browser_url": template.format(q=quote(keyword, safe="")) if template else None})
    return {"kind": "navigation_plan", "results_fetched": False, "items": items}


def note_from_url(url):
    """仅解析用户/搜索给出的完整链接，不请求短链接或猜内容访问令牌。"""
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise SearchError("INVALID_NOTE_URL", "原帖链接格式不正确") from None
    if parsed.hostname in ("xhslink.com", "www.xhslink.com"):
        raise SearchError("SHORT_LINK", "请先在浏览器打开分享短链接，再传入完整原帖地址")
    if parsed.scheme not in ("http", "https") or parsed.hostname not in ("xiaohongshu.com", "www.xiaohongshu.com"):
        raise SearchError("INVALID_NOTE_URL", "需要小红书完整原帖链接")
    match = re.fullmatch(r"/(?:explore|discovery/item|search_result)/([A-Za-z0-9]+)/?", parsed.path)
    tokens = parse_qs(parsed.query).get("xsec_token", [])
    if not match or len(tokens) != 1 or not tokens[0].strip():
        raise SearchError("NOTE_ACCESS_PARAMS_MISSING", "链接缺少明确的笔记 id 或 xsec_token，请从搜索结果重新定位")
    return match.group(1), tokens[0]


def upstream_code(data):
    value = data.get("code") if isinstance(data, dict) else None
    return value if isinstance(value, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", value) else None


class XhsClient:
    def __init__(self, timeout):
        self.base = os.environ.get("CN_SEARCH_XHS_URL", "http://127.0.0.1:18060").rstrip("/")
        try:
            parsed = urlsplit(self.base)
            valid = (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")
                     and parsed.port != 0 and not (parsed.path or parsed.query or parsed.fragment
                                                  or parsed.username or parsed.password))
        except ValueError:
            valid = False
        if not valid:
            raise SearchError("INVALID_ENDPOINT", "CN_SEARCH_XHS_URL 必须为端口有效的本机 HTTP 根地址")
        self.timeout = timeout
        self.token = os.environ.get("CN_SEARCH_XHS_TOKEN", "")
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, path, payload=None):
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            with self.opener.open(Request(self.base + path, data=data, headers=headers), timeout=self.timeout) as response:
                result = json.load(response)
        except HTTPError as error:
            # 只保留已知格式的错误代码，不打印上游 details 或原始错误正文。
            try:
                code = upstream_code(json.loads(error.read(65536)))
            except (ValueError, UnicodeError):
                code = None
            details = {"http_status": error.code}
            if code:
                details["upstream_code"] = code
            category, message = {
                401: ("SERVICE_AUTH_REQUIRED", "本机服务鉴权失败，请检查令牌配置"),
                403: ("ACCESS_DENIED", "服务拒绝访问，未获得有效内容"),
                404: ("API_NOT_FOUND", "接口不存在，请核对服务身份、版本和路由"),
                429: ("RATE_LIMITED", "请求被限流，停止本轮重试"),
            }.get(error.code, ("UPSTREAM_HTTP_ERROR", "上游读取失败，不能视为零条结果"))
            raise SearchError(category, message, **details) from None
        except (URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, PermissionError) or getattr(reason, "winerror", None) == 10013:
                raise SearchError("NETWORK_BLOCKED", "执行环境禁止本机通信，不能据此判断服务离线") from None
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise SearchError("REQUEST_TIMEOUT", "服务未及时返回；本次没有取得可判断的结果") from None
            raise SearchError("SERVICE_UNAVAILABLE", "未能连接本机小红书服务，可使用现有浏览器") from None
        except (ValueError, UnicodeError):
            raise SearchError("INVALID_RESPONSE", "接口未返回有效 JSON，请核对服务和版本") from None
        if not isinstance(result, dict) or result.get("success") is not True or "data" not in result:
            code = upstream_code(result)
            raise SearchError("UPSTREAM_FAILED", "上游未确认成功，不能视为零条结果",
                              **({"upstream_code": code} if code else {}))
        return result

    def status(self):
        data = self.request("/api/v1/login/status")["data"]
        if not isinstance(data, dict) or not isinstance(data.get("is_logged_in"), bool):
            raise SearchError("INVALID_RESPONSE", "登录响应缺少明确的 is_logged_in 状态")
        if not data["is_logged_in"]:
            raise SearchError("LOGIN_REQUIRED", "小红书尚未登录，请生成并显示二维码让用户扫码", 3)
        return {"success": True, "is_logged_in": True}

    def login(self, output):
        path = Path(os.path.abspath(output))
        if path.exists():
            raise SearchError("OUTPUT_EXISTS", "二维码输出文件已存在，请选择新的临时文件名")
        data = self.request("/api/v1/login/qrcode")["data"]
        if not isinstance(data, dict) or not isinstance(data.get("is_logged_in"), bool):
            raise SearchError("INVALID_RESPONSE", "二维码接口缺少明确登录状态")
        if data["is_logged_in"]:
            return {"success": True, "is_logged_in": True}
        encoded = data.get("img", "")
        try:
            if encoded.startswith("data:"):
                encoded = encoded.split(",", 1)[1]
            raw = base64.b64decode(encoded, validate=True)
        except (AttributeError, IndexError, ValueError, binascii.Error):
            raise SearchError("INVALID_QR_IMAGE", "接口未返回可解码的二维码图片") from None
        if raw.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "image/png"
        elif raw.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        else:
            raise SearchError("INVALID_QR_IMAGE", "二维码不是支持的 PNG/JPEG 图片")
        try:
            with path.open("xb") as handle:
                handle.write(raw)
        except OSError:
            raise SearchError("OUTPUT_WRITE_FAILED", "无法写入二维码，请检查临时目录和文件权限") from None
        return {"success": True, "is_logged_in": False, "status": "awaiting_user_scan",
                "image_path": str(path), "mime_type": mime, "expires_in": data.get("timeout"),
                "next_action": "显示图片给用户扫码，随后用 xhs status 验证；此响应不代表登录成功"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    link_parser = commands.add_parser("links", help="只生成查询和导航链接")
    link_parser.add_argument("keyword", type=nonempty)
    link_parser.add_argument("--platform", action="append", choices=PLATFORMS, required=True)
    xhs = commands.add_parser("xhs", help="访问已经运行的本机小红书服务")
    actions = xhs.add_subparsers(dest="action", required=True)
    for action in ("health", "status", "login", "search", "detail"):
        sub = actions.add_parser(action)
        sub.add_argument("--timeout", type=float, default=45)
        if action == "login":
            sub.add_argument("--output", required=True)
        elif action == "search":
            sub.add_argument("keyword", type=nonempty)
            sub.add_argument("--sort", choices=SORTS, default="综合")
        elif action == "detail":
            identity = sub.add_mutually_exclusive_group(required=True)
            identity.add_argument("--url", type=nonempty)
            identity.add_argument("--feed-id", type=nonempty)
            sub.add_argument("--xsec-token", type=nonempty)
            sub.add_argument("--comments", type=comment_limit, default=20)
            sub.add_argument("--replies", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "links":
        return links(args.keyword, args.platform)
    if not 0 < args.timeout <= 180:
        parser.error("--timeout 须大于 0 且不超过 180 秒")
    if args.action == "detail":
        if args.url and args.xsec_token:
            parser.error("--url 已包含访问参数，不要另传 --xsec-token")
        if args.url:
            args.feed_id, args.xsec_token = note_from_url(args.url)
        elif not args.xsec_token:
            parser.error("--feed-id 必须配合同条结果的 --xsec-token")
    client = XhsClient(args.timeout)
    if args.action == "health":
        result = client.request("/health")
        if not isinstance(result["data"], dict) or result["data"].get("service") != "xiaohongshu-mcp":
            raise SearchError("SERVICE_MISMATCH", "该端口没有确认自己是 xiaohongshu-mcp")
        return {"success": True, "service": "xiaohongshu-mcp", "version": result["data"].get("version"),
                "login_checked": False}
    if args.action == "status":
        return client.status()
    if args.action == "login":
        return client.login(args.output)
    if args.action == "search":
        result = client.request("/api/v1/feeds/search", {"keyword": args.keyword, "filters": {"sort_by": args.sort}})
        data = result["data"]
        if not isinstance(data, dict) or not isinstance(data.get("feeds"), list):
            raise SearchError("INVALID_RESPONSE", "搜索响应缺少 feeds 列表，不能解释为没有结果")
        # 非空命中无需每次额外启动浏览器验登录；空结果须排除登录失效。
        if not data["feeds"]:
            client.status()
        return result
    return client.request("/api/v1/feeds/detail", {
        "feed_id": args.feed_id, "xsec_token": args.xsec_token, "load_all_comments": True,
        "comment_config": {"max_comment_items": args.comments, "click_more_replies": args.replies},
    })


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(json.dumps(main(), ensure_ascii=False, indent=2))
    except SearchError as error:
        print(json.dumps(error.result(), ensure_ascii=False))
        sys.exit(error.exit_code)
