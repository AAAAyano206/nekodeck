"""启动入口：把配置、控制台和聚合服务装起来。"""

from __future__ import annotations

import webbrowser
from pathlib import Path

from .api import App, make_server
from .config import DeckConfig


def build_app(data_dir: Path, config: DeckConfig = None) -> App:
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    config = config or DeckConfig.load(data_dir)
    return App(config, data_dir)


def run(data_dir: Path, host: str = None, port: int = None, open_browser: bool = False) -> None:
    app = build_app(data_dir)
    host = host or app.config.host
    port = port or app.config.port
    app.inspector.start(app.config)
    server = make_server(app, host, port)
    url = "http://%s:%s" % ("127.0.0.1" if host in ("", "0.0.0.0", "::") else host, server.server_port)
    print("Neko Deck 起来了喵：%s" % url)
    print("实例 %d 个，管理 token 在 %s" % (len(app.config.instances), app.data_dir / "token"))
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n收摊喵")
    finally:
        app.inspector.stop()
        server.server_close()
