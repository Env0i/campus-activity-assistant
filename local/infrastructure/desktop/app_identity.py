# -*- coding: utf-8 -*-
"""用户看得到的名字与应用身份（决策 022）。

窗口标题、顶栏、托盘提示与通知来源只写显示名；开始菜单、桌面快捷方式、
「应用和功能」、任务管理器「启动应用」与 EXE 版本信息写系统列表名，
这样搜中文「二课」也能找到。

内部标识（EXE 文件名、安装目录、数据目录、安装器 AppId、启动项值名、仓库名）
一律不动：改了旧版会升级不上，或者找不到已经保存的登录。

@author Env0i
"""
from __future__ import annotations

# 程序里面写显示名；Windows 的系统列表处写列表名。
DISPLAY_NAME = "Admit"
LISTING_NAME = "Admit 二课"
# 应用标识：通知与任务栏按它分组，开始菜单与桌面快捷方式带同一个值。
APP_USER_MODEL_ID = "Env0i.Admit"
# 发布者：安装器、EXE 版本信息与外链署名统一用它。
PUBLISHER = "Env0i"


def set_app_user_model_id(value: str = APP_USER_MODEL_ID) -> bool:
    """把本进程的应用标识告诉 Windows；失败只返回 False，绝不拦启动。

    要在建窗口之前调用：窗口建好以后，任务栏与通知已经按别处归了组。
    """
    try:
        import ctypes  # noqa: PLC0415 - 只有 Windows 才有这个 API
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(str(value))
        return True
    except Exception:  # noqa: BLE001 - 非 Windows 或 API 缺失都不该拦住启动
        return False
