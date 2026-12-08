"""发布页组件资产解析：按版本标签取清单，把网络与清单错误分成界面能直接显示的几类。

只在用户点下载时做一次只读网络查询；update_check 模块与组件中文名由调用方传入，
测试对 app._update_check 的替身因此照常生效。不碰凭据、数据目录与安装流程。

@author Env0i
"""
from __future__ import annotations

import socket
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError


def resolve_component_asset(version: str, feature: str, *, update_check: Any,
                            title_of: Callable[[str], str]) -> dict[str, Any]:
    """解析 Release 里的组件资产：拿不到、清单不对、限速必须分开说。"""
    try:
        update_check.parse_version(version)
        # G1：按标签拼清单直链，不请求 api.github.com（未登录接口按出口 IP 限流）
        raw_manifest = update_check._fetch_bytes(
            update_check.tag_manifest_url(version), update_check.MAX_MANIFEST_BYTES,
            "TianSoftActivityPreRegistration-component-manifest")
        payload = update_check.payload_from_manifest(raw_manifest, version)
        split_verdict = update_check.resolve_component_assets(
            payload, version, raw_manifest, feature)
        verdict = update_check.resolve_component_asset(
            payload, version, raw_manifest, feature)
        if split_verdict.get("state") == "available":
            return {"ok": True, "assets": split_verdict["assets"],
                    "asset": verdict.get("asset") if verdict.get("state") == "available" else None}
    except HTTPError as exc:
        if exc.code in (403, 429):
            return {"ok": False, "error": "rate_limited",
                    "text": "GitHub 暂时限制了查询次数，过一会再试，或到发布页手动下载。"}
        if exc.code == 404:
            return {"ok": False, "error": "no_component",
                    "text": "这个版本没有发布%s组件包。" % title_of(feature)}
        return {"ok": False, "error": "http_error",
                "text": "GitHub 暂时无法响应，请稍后重试。"}
    except (TimeoutError, socket.timeout):
        return {"ok": False, "error": "timeout", "text": "查询组件包信息超时，请重试。"}
    except URLError as exc:
        code = ("timeout" if isinstance(exc.reason, (TimeoutError, socket.timeout))
                else "network_error")
        return {"ok": False, "error": code, "text": "暂时连不上 GitHub，请检查网络后重试。"}
    except (ValueError, UnicodeError, TypeError):
        return {"ok": False, "error": "manifest_invalid",
                "text": "组件包清单不可用，已停止下载。"}
    except OSError:
        return {"ok": False, "error": "network_error",
                "text": "暂时连不上 GitHub，请检查网络后重试。"}
    if verdict.get("state") != "available":
        return {"ok": False,
                "error": str(verdict.get("error_code") or verdict.get("state") or "no_component"),
                "text": str(verdict.get("text") or "组件包不可用。")}
    return {"ok": True, "asset": verdict["asset"]}
