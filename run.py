"""Start the local Mingle workspace in a browser."""
import argparse
import webbrowser

from desktop import serve
from rebuild.credential import configure_cloud


def open_workspace(port: int, token: str) -> None:
    print(f"Mingle 已启动（127.0.0.1:{port}）。按 Ctrl+C 停止。", flush=True)
    if not webbrowser.open(f"http://127.0.0.1:{port}/mingle#token={token}"):
        print("无法打开浏览器。请设置默认浏览器后重新启动。", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", action="store_true", help="启用百炼，会发送转写文本和剪辑要求，可能产生费用。")
    args = parser.parse_args()
    if args.cloud:
        print("已选择百炼模式，转写文本及剪辑要求、播客素材及文稿可能发送至云端，可能产生费用。")
    configure_cloud(args.cloud)
    serve(open_workspace)


if __name__ == "__main__":
    main()
