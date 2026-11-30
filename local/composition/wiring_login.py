"""登录链路：重登中继与自动重登调度的组装。

依赖方向：app.py 可以导入本包，本包可以导入三层；反过来不行——domain /
application / infrastructure 都不许导入 composition。每个 build_xxx(api, ns)
只做原来写在 app.py 里那一处构造所做的事：self 换成 api，app.py 的模块级名字
（常量、函数、类、导入进来的模块别名）一律经 ns 取，测试按 app.X 打的补丁
因此照常在调用时生效，不因为搬家而失效。

@author Author
"""


def build_relay_service(api, ns):
    # 手机重登中继：凭据只在进程内存，singleflight，成功才建时钟锚点
    built = ns._login_relay_service.LoginRelayService(
        spawn=api._spawn_relay_worker, now=ns.time.monotonic,
        emit=api._emit, log=api._log_event,
        on_success=api._anchor_login_success,
        on_finish=api._relay_finished,
        classify_captcha=api._classify_captcha, manual_after=ns._MANUAL_RELOGIN_AFTER)
    return built


def build_auto_relogin(api, ns):
    # 调度器的端口写成 lambda：它读的是 Api 上那几个旧名字，替身改哪个名字都立刻生效
    monitor = ns.AutoReloginMonitor(
        now=ns.time.monotonic, check=api.check,
        start=lambda: api._begin_auto_relogin(),
        eligible=lambda: api._auto_relogin_eligible(),
        state=lambda: api._relay.state(),
        paused=lambda: api._auto_relogin_paused(),
        log=lambda *args, **kwargs: api._log_event(*args, **kwargs),
        ready=lambda: api._silent_relogin_ready(),
        on_change=lambda view: api._emit("login_auto", view))
    if not ns.DEMO:
        monitor.start()
    return monitor
