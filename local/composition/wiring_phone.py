"""手机访问链路：手机访问服务与 Cloudflare 隧道的组装。

依赖方向：app.py 可以导入本包，本包可以导入三层；反过来不行——domain /
application / infrastructure 都不许导入 composition。每个 build_xxx(api, ns)
只做原来写在 app.py 里那一处构造所做的事：self 换成 api，app.py 的模块级名字
（常量、函数、类、导入进来的模块别名）一律经 ns 取，测试按 app.X 打的补丁
因此照常在调用时生效，不因为搬家而失效。

@author Author
"""


def build_phone_service(api, ns):
    # 手机受限访问（默认关闭）：配对/会话只活在内存里，事件走有界缓冲。
    # 这里不建 socket——只有显式 start_phone_access 才监听。
    built = ns._phone_service.PhoneAccessService(
        actions=api._phone_actions(), now=api._clock_now, state_of=api._phone_raw_state,
        device_store=ns._phone_session_store.PhoneSessionStore(ns.DEVICE_FILE),
        log=ns.phone_log,
        server_factory=lambda host, port, svc, public_host="", public_scheme="http": ns._phone_http.PhoneHttpServer(
            host, port, svc, public_host=public_host, public_scheme=public_scheme,
            log=ns.phone_log))
    return built


def build_cloudflare_tunnel(api, ns):
    built = ns._tunnel_manager.CloudflareTunnel(
        ns._tunnel_manager.resolve_cloudflared(resource_root=ns.RESOURCE_ROOT, here=ns.HERE, root=ns.DATA_DIR),
        popen=ns._tunnel_manager.spawn_cloudflared,
        # 每次真正拉起隧道前再核一遍组件：缓存路径可能已被替换或删除
        verify=lambda path: ns._tunnel_manager.verify_managed_cloudflared(path, root=ns.DATA_DIR),
        usage=lambda path: ns._component_packages.cloudflared_usage(path, root=ns.DATA_DIR))
    return built
