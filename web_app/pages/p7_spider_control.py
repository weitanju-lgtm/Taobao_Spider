import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

import re
import streamlit as st
import pandas as pd
import subprocess
import time
import threading

from utils.db import query_products


def _get_project_root():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def _get_venv_python():
    root = os.path.abspath(_get_project_root())
    parent = os.path.dirname(root)
    for venv_dir in [os.path.join(parent, ".venv313"), os.path.join(parent, ".venv")]:
        python_exe = os.path.join(venv_dir, "Scripts", "python.exe")
        if os.path.exists(python_exe):
            return python_exe
    return sys.executable


def _get_log_path():
    root = _get_project_root()
    log_dir = os.path.join(root, "logs")
    os.makedirs(log_dir, exist_ok=True)
    return os.path.join(log_dir, "crawl_output.log")


def _read_log_tail(max_lines=100):
    log_path = _get_log_path()
    if not os.path.exists(log_path):
        return []
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        return [line.rstrip("\n") for line in lines[-max_lines:]]
    except Exception:
        return []


def _run_crawler(keywords, max_pages):
    """在后台线程中运行爬虫子进程。"""
    project_root = _get_project_root()
    python_exe = _get_venv_python()
    log_path = _get_log_path()

    with open(log_path, "w", encoding="utf-8") as f:
        f.write(f"=== 爬虫启动: {keywords} | 页数: {max_pages} ===\n")
        f.write(f"Python: {python_exe}\n\n")

    env = os.environ.copy()
    env["SCRAPY_SETTINGS_MODULE"] = "scrapy_taobao.settings"
    env["PYTHONUNBUFFERED"] = "1"
    cmd = [
        python_exe, "-u", "-m", "scrapy", "crawl", "taobao_selenium",
        "-a", f"keywords={keywords}",
        "-a", f"max_pages={max_pages}",
        "-a", "login_wait=60",
    ]
    try:
        with open(log_path, "a", encoding="utf-8", errors="replace") as log_f:
            process = subprocess.Popen(
                cmd, cwd=project_root, env=env,
                stdout=log_f, stderr=subprocess.STDOUT,
            )
        # 将进程信息存入 session_state
        st.session_state._crawl_process = process
        st.session_state._crawl_running = True

        process.wait()
        st.session_state._crawl_running = False
        st.session_state._crawl_returncode = process.returncode

        # 解析抓取结果
        log_lines = _read_log_tail(500)
        output_text = "\n".join(log_lines)
        match = re.search(r"'item_scraped_count':\s*(\d+)", output_text)
        item_count = int(match.group(1)) if match else 0
        st.session_state._crawl_item_count = item_count

        if process.returncode == 0 and item_count > 0:
            st.session_state._crawl_success = True
            st.session_state._crawl_fail_reason = None
        else:
            st.session_state._crawl_success = False
            if process.returncode != 0:
                st.session_state._crawl_fail_reason = (
                    f"进程异常退出 (code={process.returncode})，查看下方日志详情"
                )
            elif item_count == 0:
                st.session_state._crawl_fail_reason = (
                    "未采集到商品数据 —— 可能原因：页面结构变化、"
                    "反爬拦截、或搜索结果为空"
                )
            else:
                st.session_state._crawl_fail_reason = "未知错误"
    except Exception as e:
        st.session_state._crawl_running = False
        st.session_state._crawl_error = str(e)


def run():
    st.markdown("""
    <div class="page-hero">
        <h1>🕷️ 爬虫控制面板</h1>
        <p>管理爬虫任务、配置采集参数、查看实时日志与系统状态</p>
    </div>
    """, unsafe_allow_html=True)

    # ---- 初始化 session state（使用 _ 前缀避免与 UI 状态冲突）----
    defaults = {
        "_crawl_running": False,
        "_crawl_process": None,
        "_crawl_returncode": None,
        "_crawl_error": None,
        "_crawl_start_time": None,
        "_crawl_success": None,
        "_crawl_item_count": 0,
        "_crawl_fail_reason": None,
        "_crawl_thread": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

    # ---- 采集配置 ----
    st.subheader("⚙️ 采集配置")
    col_kw, col_pg = st.columns([2, 1])
    with col_kw:
        keyword = st.text_input("搜索关键词", value="笔记本电脑", key="keyword_input")
    with col_pg:
        max_pages = st.slider("爬取页数", min_value=1, max_value=10, value=1, key="pages_slider")

    batch_mode = st.checkbox("📋 批量关键词模式", key="batch_mode")
    if batch_mode:
        batch_keywords = st.text_area(
            "输入多个关键词（每行一个，或用逗号分隔）",
            value="笔记本电脑\n手机\n耳机",
            height=100,
            key="batch_keywords",
        )
        lines = batch_keywords.replace(",", "\n").split("\n")
        final_keywords = ",".join(k.strip() for k in lines if k.strip())
    else:
        final_keywords = keyword.strip()

    st.markdown("---")
    st.subheader("🚀 启动爬虫")

    # ---- 使用 _ 前缀的 session 变量来追踪真实爬虫状态 ----
    rn = st.session_state._crawl_running
    rc = st.session_state._crawl_returncode
    success = st.session_state._crawl_success

    if rn:
        elapsed = time.time() - (st.session_state._crawl_start_time or time.time())
        st.info(f"⏳ 爬虫运行中... 已运行 {elapsed:.0f} 秒")
        # 使用 Streamlit 原生自动刷新替代 JS reload
        st.caption("日志每 3 秒自动刷新 — 请等待或手动点击下方按钮")
        if st.button("🔄 手动刷新", key="manual_refresh"):
            st.rerun()
    elif rc is not None:
        if rc == 0:
            st.success("✅ 爬虫运行完成")
        else:
            st.error(f"❌ 爬虫异常退出 (code={rc})")
        if st.session_state._crawl_start_time:
            elapsed = time.time() - st.session_state._crawl_start_time
            st.caption(f"耗时: {elapsed:.1f} 秒")
    elif st.session_state._crawl_error:
        st.error(f"❌ 启动失败: {st.session_state._crawl_error}")
    else:
        col_start, col_kw2 = st.columns([1, 2])
        with col_start:
            if st.button("🚀 启动爬虫", type="primary", key="start_crawl_btn"):
                st.session_state._crawl_returncode = None
                st.session_state._crawl_error = None
                st.session_state._crawl_start_time = time.time()
                st.session_state._crawl_success = None
                st.session_state._crawl_item_count = 0
                st.session_state._crawl_fail_reason = None

                thread = threading.Thread(
                    target=_run_crawler,
                    args=(final_keywords, max_pages),
                    daemon=True,
                )
                thread.start()
                st.session_state._crawl_thread = thread
                st.session_state._crawl_running = True
                time.sleep(1.5)
                st.rerun()
        with col_kw2:
            st.caption(f"关键词: {final_keywords} | 页数: {max_pages}")

    # ---- 爬虫执行结果 ----
    if not rn and success is True:
        st.success(
            f"✅ 爬取成功 —— 共采集 **{st.session_state._crawl_item_count}** 条商品，"
            f"耗时 {time.time() - st.session_state._crawl_start_time:.0f} 秒"
        )
        # 刷新数据库计数
        st.session_state.db_product_count = 0
        try:
            import sqlite3
            from utils.config import DBConfig
            if os.path.exists(DBConfig.SQLITE_PATH):
                conn = sqlite3.connect(DBConfig.SQLITE_PATH)
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM products")
                st.session_state.db_product_count = cursor.fetchone()[0]
                conn.close()
        except Exception:
            pass
    elif not rn and success is False:
        reason = st.session_state._crawl_fail_reason or "未知错误"
        st.error(f"❌ 爬取失败 —— {reason}")
        output_text = "\n".join(_read_log_tail(40))
        st.code(output_text or "(无日志输出)", language=None)

    # ---- 自动刷新机制：爬虫运行时用 st.rerun 循环 ----
    if rn:
        time.sleep(3)
        st.rerun()

    # ---- 重试按钮 ----
    if rc is not None and rc != 0:
        if st.button("🔄 重试", key="retry_btn"):
            st.session_state._crawl_returncode = None
            st.session_state._crawl_error = None
            st.session_state._crawl_success = None
            st.session_state._crawl_fail_reason = None
            st.rerun()

    # ---- 爬虫输出日志 ----
    with st.expander("📋 爬虫输出日志", expanded=rn):
        st.caption(f"当前 Python: `{sys.executable}` | 爬虫 Python: `{_get_venv_python()}`")
        log_lines = _read_log_tail(80)
        if log_lines:
            st.code("\n".join(log_lines), language=None)
        else:
            st.caption("暂无日志输出（爬虫启动中，请稍候...）")

    st.markdown("---")
    st.subheader("📊 系统状态")

    col_redis, col_db = st.columns(2)

    with col_redis:
        try:
            import redis as _redis
            from utils.config import RedisConfig as _RC
            _client = _redis.Redis(
                host=_RC.HOST, port=_RC.PORT, db=_RC.DB,
                password=_RC.PASSWORD, decode_responses=True,
                socket_connect_timeout=5,
            )
            _client.ping()
            dedup_total = _client.scard(_RC.DEDUP_SET_KEY)
            queue_len = _client.llen(_RC.URL_QUEUE_KEY)
            st.success("✅ Redis 已连接")
            st.metric("去重记录数", dedup_total)
            st.metric("队列待处理", queue_len)
            st.caption(f"{_RC.HOST}:{_RC.PORT}  db={_RC.DB}")
        except Exception:
            st.warning("Redis 未连接 —— 爬虫使用内存去重")

    with col_db:
        try:
            import sqlite3
            from utils.config import DBConfig
            total = 0
            if os.path.exists(DBConfig.SQLITE_PATH):
                conn = sqlite3.connect(DBConfig.SQLITE_PATH)
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM products")
                total = cursor.fetchone()[0]
                conn.close()
            st.success("✅ SQLite 已连接")
            st.metric("商品总数", total)
        except Exception as e:
            st.error(f"SQLite 连接失败: {e}")

    st.markdown("---")
    st.subheader("📦 最新采集数据")

    if st.button("🔍 查看最新数据", type="secondary", key="view_latest"):
        try:
            latest = query_products(limit=20)
            if latest:
                df = pd.DataFrame(latest)
                display_cols = ["name", "price", "sales", "shop", "keyword", "crawl_time"]
                avail_cols = [c for c in display_cols if c in df.columns]
                st.dataframe(df[avail_cols], width="stretch", hide_index=True, height=400)
                st.caption(f"共 {len(latest)} 条最新记录")
            else:
                st.warning("暂无采集数据，请先启动爬虫")
        except Exception as e:
            st.error(f"查询失败: {e}")
