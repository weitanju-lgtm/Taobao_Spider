"""
淘宝爬虫项目 — 一键启动脚本。
用法:
  python run.py spider  [--keywords 手机,耳机] [--pages 3]
  python run.py web
  python run.py all    [--keywords 手机] [--pages 2]
  python run.py init
"""
import os
import sys
import subprocess
import time
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.config import RedisConfig
from utils.db import create_tables
from utils.logger import setup_logger

logger = setup_logger("run")


def _get_project_root():
    return os.path.dirname(os.path.abspath(__file__))


def _get_venv_python():
    """优先使用虚拟环境中的 Python"""
    root = _get_project_root()
    parent = os.path.dirname(root)
    for venv_dir in [os.path.join(parent, ".venv313"), os.path.join(parent, ".venv")]:
        python_exe = os.path.join(venv_dir, "Scripts", "python.exe")
        if os.path.exists(python_exe):
            return python_exe
    return sys.executable


def check_redis():
    try:
        import redis
        client = redis.Redis(
            host=RedisConfig.HOST, port=RedisConfig.PORT,
            db=RedisConfig.DB, password=RedisConfig.PASSWORD,
            socket_connect_timeout=5,
        )
        client.ping()
        logger.info("Redis 连接成功")
        return True
    except Exception:
        logger.warning("Redis 未运行，将使用内存模式（分布式功能不可用）")
        return False


def init_database():
    os.makedirs(os.path.join(_get_project_root(), "data"), exist_ok=True)
    os.makedirs(os.path.join(_get_project_root(), "logs"), exist_ok=True)
    os.makedirs(os.path.join(_get_project_root(), "exports"), exist_ok=True)
    create_tables()
    logger.info("数据库初始化完成")


def start_spider(keywords="笔记本电脑", pages=1):
    logger.info("启动爬虫: keywords=%s, pages=%d", keywords, pages)
    python_exe = _get_venv_python()
    project_root = _get_project_root()
    cmd = [
        python_exe, "-m", "scrapy", "crawl", "taobao_selenium",
        "-a", f"keywords={keywords}",
        "-a", f"max_pages={pages}",
        "-a", "login_wait=60",
    ]
    proc = subprocess.Popen(
        cmd, cwd=project_root,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace",
    )
    for line in proc.stdout:
        print(line, end="")
    proc.wait()
    logger.info("爬虫完成，退出码: %d", proc.returncode)


def start_web():
    logger.info("启动 Streamlit 前端...")
    python_exe = _get_venv_python()
    project_root = _get_project_root()
    cmd = [
        python_exe, "-m", "streamlit", "run",
        "web_app/app.py", "--server.address=0.0.0.0",
    ]
    subprocess.run(cmd, cwd=project_root)


def main():
    venv_python = _get_venv_python()
    if os.path.abspath(sys.executable) != os.path.abspath(venv_python):
        print(f"切换至 venv Python: {venv_python}")
        sys.exit(subprocess.call([venv_python, __file__] + sys.argv[1:]))

    os.chdir(_get_project_root())

    parser = argparse.ArgumentParser(
        description="淘宝爬虫项目 — 一键启动脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py spider --keywords 手机,耳机 --pages 3
  python run.py web
  python run.py all --keywords 笔记本电脑 --pages 2
  python run.py init
        """,
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    sp_parser = subparsers.add_parser("spider", help="启动爬虫采集数据")
    sp_parser.add_argument("--keywords", default="笔记本电脑", help="搜索关键词，逗号分隔")
    sp_parser.add_argument("--pages", type=int, default=1, help="爬取页数")

    subparsers.add_parser("web", help="启动 Streamlit 前端")
    subparsers.add_parser("init", help="仅初始化数据库")

    all_parser = subparsers.add_parser("all", help="爬虫 + 前端一键启动")
    all_parser.add_argument("--keywords", default="笔记本电脑", help="搜索关键词")
    all_parser.add_argument("--pages", type=int, default=1, help="爬取页数")

    args = parser.parse_args()

    init_database()
    check_redis()

    if args.command == "spider":
        start_spider(keywords=args.keywords, pages=args.pages)
    elif args.command == "web":
        start_web()
    elif args.command == "all":
        import threading
        t = threading.Thread(
            target=start_spider, args=(args.keywords, args.pages), daemon=True
        )
        t.start()
        time.sleep(3)
        start_web()
    elif args.command == "init":
        logger.info("数据库已初始化")
    else:
        # 无参数时回退到交互模式
        print("=" * 55)
        print("  淘宝爬虫项目 - 一键启动脚本")
        print("=" * 55)
        print()
        print("  1) 启动爬虫（采集数据）")
        print("  2) 启动前端（数据展示）")
        print("  3) 一键启动（爬虫 + 前端）")
        print("  4) 仅初始化数据库")
        print()
        choice = input("请选择 (1-4): ").strip()

        init_database()
        check_redis()

        if choice == "1":
            kw = input("关键词 (逗号分隔，默认: 笔记本电脑): ").strip() or "笔记本电脑"
            pg = input("页数 (默认: 1): ").strip() or "1"
            start_spider(keywords=kw, pages=int(pg))
        elif choice == "2":
            start_web()
        elif choice == "3":
            import threading
            kw = input("关键词 (逗号分隔，默认: 笔记本电脑): ").strip() or "笔记本电脑"
            pg = input("页数 (默认: 1): ").strip() or "1"
            t = threading.Thread(
                target=start_spider, args=(kw, int(pg)), daemon=True
            )
            t.start()
            time.sleep(3)
            start_web()
        elif choice == "4":
            logger.info("数据库已初始化")
        else:
            print("无效选择")


if __name__ == "__main__":
    main()
