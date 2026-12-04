"""Api 的组件与更新桥接方法（从 local/app.py 的 Api 拆出）。

本文件收 ApiComponentsMixin：高级功能组件的下载/安装/移除转发，以及更新检查、
下载、取消与启动。

pywebview 按 dir(obj) 收集公开方法，Mixin 继承的普通实例方法与 Api 自有方法
等价暴露；因此这里只许普通实例方法，不许公开 @staticmethod、公开内部类或带
__module__ 的公开类属性，新 property 与内部辅助一律下划线开头。

方法体读 app.py 模块级名字一律经 _app_mod() 在调用时取：写 ns.X，或函数开头
写同名局部。_make_* 保持「return _wiring_x.build_y(self, _app_mod())」的固定
写法，锁图守卫靠它穿透进 wiring 文件追踪端口锁。锁图守卫把本类方法并入 Api
统计，锁等级与冻结表都按 Api 归属比较。

@author Env0i
"""

from __future__ import annotations

from composition import wiring_components as _wiring_components
from composition import wiring_desktop as _wiring_desktop
from composition.app_helpers import _app_mod


class ApiComponentsMixin:
    def _make_component_actions(self):
        return _wiring_components.build_component_actions(self, _app_mod())

    # ---------- __init__ 里直接构造的服务：同样各留一行转发 ----------
    # 并发守卫只认「self._x = self._make_x()」这种写法，所以每个服务都补一个工厂。

    def _make_update_service(self):
        return _wiring_desktop.build_update_service(self, _app_mod())

    def _make_phone_component_service(self):
        return _wiring_components.build_phone_component_service(self, _app_mod())

    def _make_ocr_component_service(self):
        return _wiring_components.build_ocr_component_service(self, _app_mod())

    def _component_service_kwargs(self, feature, resolver, install, commit, on_installed):
        ns = _app_mod()
        return {
            "feature": feature, "root": ns.DATA_DIR, "download": ns.updater.download_installer,
            "asset_resolver": resolver, "install": install, "on_installed": on_installed,
            "inspect_artifact": ns._component_packages.inspect_artifact, "commit_artifact_group": commit,
            "version": ns._component_packages.version, "inspect": ns._component_packages.inspect_archive,
            "status": ns._advanced_features.package_status, "remover": ns._component_packages.remove,
            "find_cached_artifact": ns._component_packages.find_cached_artifact,
            "cache_artifact": ns._component_packages.cache_artifact, "artifacts": ns._component_packages.ARTIFACTS,
            "cloudflared_version": ns._component_packages.CLOUDFLARED_VERSION,
            "on_finished": lambda: self._component_finished(feature), "log": ns.phone_log,
        }

    # ---------- 可选高级功能与本机凭据 ------------------------------------
    def _resolve_component_asset(self, version: str,
                                 feature: str = "") -> dict:
        """解析 Release 里的组件资产（网络只在用户点下载时用）。

        `application` 层不允许直接 import `update_check`（分层契约），所以这层
        网络与错误分类留在 composition root：拿不到、清单不对、限速必须分开说。
        """
        ns = _app_mod()
        feature = feature or ns._advanced_features.PHONE_CONTROL
        try:
            ns._update_check.parse_version(version)
            # G1：按标签拼清单直链，不请求 api.github.com（未登录接口按出口 IP 限流）
            raw_manifest = ns._update_check._fetch_bytes(
                ns._update_check.tag_manifest_url(version), ns._update_check.MAX_MANIFEST_BYTES,
                "TianSoftActivityPreRegistration-component-manifest")
            payload = ns._update_check.payload_from_manifest(raw_manifest, version)
            split_verdict = ns._update_check.resolve_component_assets(
                payload, version, raw_manifest, feature)
            verdict = ns._update_check.resolve_component_asset(
                payload, version, raw_manifest, feature)
            if split_verdict.get("state") == "available":
                return {"ok": True, "assets": split_verdict["assets"],
                        "asset": verdict.get("asset") if verdict.get("state") == "available" else None}
        except ns.HTTPError as exc:
            if exc.code in (403, 429):
                return {"ok": False, "error": "rate_limited",
                        "text": "GitHub 暂时限制了查询次数，过一会再试，或到发布页手动下载。"}
            if exc.code == 404:
                return {"ok": False, "error": "no_component",
                        "text": "这个版本没有发布%s组件包。" % ns._component_title(feature)}
            return {"ok": False, "error": "http_error",
                    "text": "GitHub 暂时无法响应，请稍后重试。"}
        except (TimeoutError, ns.socket.timeout):
            return {"ok": False, "error": "timeout", "text": "查询组件包信息超时，请重试。"}
        except ns.URLError as exc:
            code = ("timeout" if isinstance(exc.reason, (TimeoutError, ns.socket.timeout))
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

    def _install_downloaded_component(self, archive, key, *, root=None):
        return self._component_actions.replace_downloaded(key, archive, root=root)

    def _commit_downloaded_component_group(self, feature, artifacts, *, root=None):
        return self._component_actions.replace_downloaded(feature, artifacts, root=root, group=True)

    def _component_finished(self, feature: str='') -> None:
        return self._component_actions.finished(feature)

    def _component_installed(self, version: str) -> None:
        ns = _app_mod()
        return self._component_actions.installed(ns._advanced_features.PHONE_CONTROL, version)

    def _install_downloaded_ocr(self, archive, key, *, root=None):
        return self._component_actions.replace_downloaded_ocr(key, archive, root=root)

    def _commit_downloaded_ocr_group(self, feature, artifacts, *, root=None):
        return self._component_actions.replace_downloaded_ocr(feature, artifacts, root=root, group=True)

    def _ocr_component_installed(self, version: str) -> None:
        ns = _app_mod()
        return self._component_actions.installed(ns._advanced_features.RELOGIN_OCR, version)

    def _component_service_for(self, key: str):
        return self._component_actions.service_for(key)

    def download_advanced_feature(self, key: str='') -> dict:
        return self._component_actions.download(key)

    def cancel_advanced_feature_download(self, key: str='') -> dict:
        return self._component_actions.cancel_download(key)

    def enable_advanced_feature(self, key: str='') -> dict:
        return self._component_actions.enable(key)

    def advanced_component_location(self, key: str='') -> dict:
        return self._component_actions.location(key)

    def open_advanced_component_dir(self, key: str='') -> dict:
        return self._component_actions.open_location(key)

    def advanced_features_state(self) -> dict:
        return self._component_actions.snapshot()

    def inspect_advanced_component(self, key: str='', path: str='') -> dict:
        return self._component_actions.inspect(key, path)

    def pick_advanced_component(self, key: str='') -> dict:
        return self._component_actions.pick(key)

    def install_advanced_feature(self, key: str='', path: str='') -> dict:
        return self._component_actions.install(key, path)

    def _install_selected_feature(self, key: str, chosen: str='') -> dict:
        return self._component_actions.install_selected(key, chosen)

    def remove_advanced_feature(self, key: str='') -> dict:
        return self._component_actions.remove(key)

    # ---------- 更新（状态与用例在 application.desktop.update_service） ----------
    def _update_is_closing(self) -> bool:
        """读一个布尔值在 CPython 里是原子的；这里不拿 Api 锁，是为了不让「服务锁 → Api 锁」嵌套。"""
        return bool(self._closing)

    def check_update(self, request_id: str) -> dict:
        """只登记轻量后台查询，不在桥接线程等待网络，也不改变报名门禁。"""
        ns = _app_mod()
        return self._updates.start_check(
            request_id, thread_factory=ns.threading.Thread, job=self._do_check_update,
            cleanup_staging=ns.updater.cleanup_staging,
            update_version_paths=ns.update_version_paths, current_version=ns.APP_VERSION)

    def _do_check_update(self, request_id: str) -> None:
        # 线程目标：fetch 端口在这里取，测试按 app.check_latest_release 替换的补丁才生效
        ns = _app_mod()
        ns._update_service.run_check(self._updates, request_id, fetch=ns.check_latest_release,
                                  current_version=ns.APP_VERSION,
                                  latest_url=ns.RELEASES_LATEST_URL, switch_available=ns.version_switch_available)

    def update_download(self, request_id: str) -> dict:
        """用户确认后启动安装器下载：单飞后台流式下载并校验，事件回推进度与结论。"""
        ns = _app_mod()
        return self._updates.start_download(request_id, thread_factory=ns.threading.Thread,
                                            job=self._do_update_download)

    def _do_update_download(self, request_id: str, installer: dict) -> None:
        # 线程目标：版本路径与下载/落盘端口都在这里取（updater 模块属性即替身缝）
        ns = _app_mod()
        self._updates.download_job(
            request_id, installer, version_switch_available=ns.version_switch_available,
            update_version_paths=ns.update_version_paths, stage_update=ns.updater.stage_update,
            download_payload=ns.updater.download_payload,
            download_installer=ns.updater.download_installer,
            cleanup_download=ns.updater.cleanup_download,
            current_version=ns.APP_VERSION, latest_url=ns.RELEASES_LATEST_URL)

    def update_cancel(self) -> dict:
        """用户取消下载：只置取消标记，下载线程在下一块之间停下并清理半成品。"""
        return self._updates.cancel()

    def update_launch(self, request_id: str) -> dict:
        """用户确认后启动已校验的安装器；启动前先回推 launching 状态。

        安装器路径：关闭主程序由调用方控制，这里不退出、不自动重启。
        版本目录切换路径：启动器拉起后主程序约 1 秒自己走「退出」关窗，切换才能继续。
        两条路径失败都不改会话和偏好。
        """
        ns = _app_mod()
        return self._updates.launch(request_id, ns._update_service.LaunchPorts(
            version_switch_available=ns.version_switch_available,
            update_version_paths=ns.update_version_paths,
            launcher_command=ns.update_launcher_command,
            spawn=ns.subprocess.Popen,
            cwd=str(ns.HERE),
            env_factory=ns._env,
            creationflags=ns.CREATE_NO_WINDOW,
            parent_pid=ns.os.getpid(),
            defer_close=ns.defer_close_action,
            request_close=lambda: self.request_window_close("exit"),
            launch_installer=ns.updater.launch_installer))

    def schedule_component_auto_update(self, window) -> None:
        return self._component_actions.schedule_auto_update(window)

    def _wait_component_settled(self, key: str, *, timeout: float=1800.0) -> str:
        return self._component_actions.wait_settled(key, timeout=timeout)
