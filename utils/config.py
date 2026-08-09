import os

# 项目根目录（taobao_spider/ 目录）
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _data_dir():
    path = os.path.join(_PROJECT_ROOT, "data")
    os.makedirs(path, exist_ok=True)
    return path


def _logs_dir():
    path = os.path.join(_PROJECT_ROOT, "logs")
    os.makedirs(path, exist_ok=True)
    return path


class RedisConfig:
    HOST = os.getenv("REDIS_HOST", "localhost")
    PORT = int(os.getenv("REDIS_PORT", "6379"))
    DB = int(os.getenv("REDIS_DB", "0"))
    PASSWORD = os.getenv("REDIS_PASSWORD") or None
    DEDUP_SET_KEY = "taobao:dupe"
    URL_QUEUE_KEY = "taobao:url_queue"
    # 连接重试
    RETRY_TIMES = 3
    RETRY_DELAY = 1.0


class SpiderConfig:
    BOT_NAME = "taobao_spider"
    DOWNLOAD_DELAY = 2
    CONCURRENT_REQUESTS = 2
    MAX_PAGES = 5
    DEFAULT_KEYWORDS = ["笔记本电脑", "手机", "耳机"]
    RETRY_TIMES = 3
    RETRY_HTTP_CODES = [500, 502, 503, 504, 408, 429]


class DBConfig:
    # 优先使用环境变量，否则使用项目 data/ 目录
    SQLITE_PATH = os.environ.get(
        "TAOBAO_DB_PATH",
        os.path.join(_data_dir(), "taobao.db"),
    )


class LogConfig:
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_DIR = _logs_dir()
    LOG_FORMAT = "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s"
    LOG_MAX_BYTES = 10 * 1024 * 1024
    LOG_BACKUP_COUNT = 5
