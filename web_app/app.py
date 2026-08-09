import os
import sys
import importlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import streamlit as st


def load_css():
    css_path = os.path.join(os.path.dirname(__file__), "styles", "custom.css")
    if os.path.exists(css_path):
        with open(css_path, "r", encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def _get_db_count():
    """统一获取商品总数，只查一次。"""
    try:
        import sqlite3
        from utils.config import DBConfig
        if os.path.exists(DBConfig.SQLITE_PATH):
            conn = sqlite3.connect(DBConfig.SQLITE_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM products")
            count = cursor.fetchone()[0]
            conn.close()
            return count
    except Exception:
        pass
    return 0


st.set_page_config(
    page_title="电商平台智能分析系统",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="collapsed",
)

load_css()

PAGES = [
    ("📊", "数据概览", "p1_data_overview"),
    ("📈", "竞品分析", "p4_competitor"),
    ("🔒", "安全监控", "p5_security"),
    ("📄", "JSON 视图", "p6_json_viewer"),
    ("🕷️", "爬虫控制", "p7_spider_control"),
    ("✏️", "数据管理", "p8_data_editor"),
]

# ── Session state navigation ──
if "current_page" not in st.session_state:
    st.session_state.current_page = "p1_data_overview"

current_module = st.session_state.current_page
current_idx = 0
for i, p in enumerate(PAGES):
    if p[2] == current_module:
        current_idx = i
        break
current_icon, current_label = PAGES[current_idx][:2]

# ── 顶部导航栏 ──
cols = st.columns([1.5] + [1] * len(PAGES), gap="small")

with cols[0]:
    st.markdown(
        '<div class="nav-brand"><div class="icon">🛒</div>电商分析系统</div>',
        unsafe_allow_html=True,
    )

for i, (icon, label, module_name) in enumerate(PAGES):
    with cols[i + 1]:
        is_active = current_module == module_name
        if st.button(
            f"{icon} {label}",
            key=f"nav_{module_name}",
            type="primary" if is_active else "secondary",
        ):
            st.session_state.current_page = module_name
            st.rerun()


def load_page_module(module_name):
    return importlib.import_module(f"web_app.pages.{module_name}")


# ── 加载当前页面 ──
try:
    mod = load_page_module(current_module)
    mod.run()
except Exception as e:
    import traceback
    st.error(f"页面加载失败 [{current_module}]: {e}")
    with st.expander("查看错误详情"):
        st.code(traceback.format_exc())

# ── 缓存商品总数到 session，避免每页重复查询 ──
if "db_product_count" not in st.session_state:
    st.session_state.db_product_count = _get_db_count()

# ── 底部信息栏 ──
st.markdown(f'''<div class="footer-info">
    <span>共 {st.session_state.db_product_count:,} 条记录</span>
    <span>Scrapy + Redis 分布式</span>
    <span>Streamlit {st.__version__}</span>
</div>''', unsafe_allow_html=True)
