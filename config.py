import logging
import logging.handlers
import os
import sys
import time
from pathlib import Path
import imageio_ffmpeg

# 动态获取项目根目录，换电脑也能直接跑
BASE_DIR = Path(__file__).resolve().parent
MEDIA_DIR = BASE_DIR / "media"
OUTPUT_DIR = BASE_DIR / "output"
MODELS_DIR = BASE_DIR / "models"
LOG_DIR = BASE_DIR / "logs"

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SUPPORTED_EXTS = (".mp3", ".mp4", ".mov", ".m4a", ".wav", ".aac")

_LOG_READY = False


class _SharedLogHandler(logging.handlers.TimedRotatingFileHandler):
    """Windows 下服务与单测等多进程共用 app.log：轮转改名会因句柄被占而失败。"""

    def doRollover(self):
        try:
            super().doRollover()
        except OSError:
            # 跳过本次轮转继续写当前文件，并把下次轮转推到天边，避免每条日志重试改名
            self.rolloverAt = self.computeRollover(int(time.time()))


def setup_logging(level: int = logging.INFO) -> Path:
    """把日志同时写到控制台和 logs/app.log（按天切分，保留 7 天）。

    后台线程出错时控制台可能已经刷没了，落文件才能事后排查。
    """
    global _LOG_READY
    log_file = LOG_DIR / "app.log"
    if _LOG_READY:
        return log_file

    LOG_DIR.mkdir(exist_ok=True)
    fmt = logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s | %(message)s", "%Y-%m-%d %H:%M:%S"
    )

    root = logging.getLogger()
    root.setLevel(level)

    file_handler = _SharedLogHandler(
        log_file, when="midnight", backupCount=7, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)

    # 这些库在 INFO 级别会刷掉大量无关请求日志
    for noisy in ("httpx2", "httpx", "httpcore", "urllib3", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _LOG_READY = True
    return log_file


def setup_env():
    """初始化 HuggingFace 缓存与 CUDA 动态库路径"""
    os.environ["HF_HOME"] = str(MODELS_DIR)
    os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

    MEDIA_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)
    MODELS_DIR.mkdir(exist_ok=True)

    # 动态查找当前虚拟环境中的 nvidia 库目录
    nvidia_dir = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    dll_bins = []
    if nvidia_dir.is_dir():
        for sub in ["cublas", "cudnn"]:
            p = nvidia_dir / sub / "bin"
            if p.is_dir():
                dll_bins.append(str(p))
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(str(p))

    if dll_bins:
        os.environ["PATH"] = os.pathsep.join(dll_bins) + os.pathsep + os.environ.get("PATH", "")
