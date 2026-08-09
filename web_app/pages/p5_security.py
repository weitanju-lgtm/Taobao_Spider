import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

import streamlit as st
import pandas as pd
import hashlib
import time
from datetime import datetime

from utils.db import get_connection, delete_products_batch


def _load_crawl_logs():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT task_id, level, message, timestamp FROM crawl_logs ORDER BY timestamp DESC LIMIT 50"
    )
    rows = cursor.fetchall()
    conn.close()
    if not rows:
        return []
    return [{"任务ID": r["task_id"], "级别": r["level"], "消息": r["message"], "时间": r["timestamp"]} for r in rows]


def _check_data_quality():
    conn = get_connection()
    cursor = conn.cursor()
    issues = []

    cursor.execute("SELECT COUNT(*) FROM products")
    total = cursor.fetchone()[0]
    if total == 0:
        conn.close()
        return issues, total, {}

    # ---- 价格异常：超过均价 5 倍 ----
    cursor.execute("SELECT AVG(price) FROM products WHERE price > 0")
    avg_price = cursor.fetchone()[0]
    if avg_price:
        threshold = avg_price * 5
        cursor.execute(
            "SELECT id, name, price FROM products WHERE price > ? ORDER BY price DESC",
            (threshold,),
        )
        rows = cursor.fetchall()
        if rows:
            issues.append({
                "type": "price_outlier",
                "label": "价格异常（超均价5倍）",
                "desc": f"阈值 ¥{threshold:,.0f}，共 {len(rows)} 条",
                "severity": "⚠️ 中",
                "affected_ids": [r["id"] for r in rows],
                "sample": [{"id": r["id"], "name": (r["name"] or "")[:60], "price": r["price"]} for r in rows[:10]],
            })

    # ---- 价格为 0 ----
    cursor.execute("SELECT id, name FROM products WHERE price = 0 OR price IS NULL")
    rows = cursor.fetchall()
    if rows:
        issues.append({
            "type": "zero_price",
            "label": "价格为0",
            "desc": f"价格缺失或为0，共 {len(rows)} 条",
            "severity": "🔴 高",
            "affected_ids": [r["id"] for r in rows],
            "sample": [{"id": r["id"], "name": (r["name"] or "")[:60], "price": 0} for r in rows[:10]],
        })

    # ---- 名称为空或过短 ----
    cursor.execute("SELECT id, name FROM products WHERE LENGTH(name) < 5")
    rows = cursor.fetchall()
    if rows:
        issues.append({
            "type": "short_name",
            "label": "名称过短",
            "desc": f"商品名称少于5个字符，共 {len(rows)} 条",
            "severity": "⚠️ 低",
            "affected_ids": [r["id"] for r in rows],
            "sample": [{"id": r["id"], "name": (r["name"] or "")[:60], "price": 0} for r in rows[:10]],
        })

    # ---- 完全重名 ----
    cursor.execute("""
        SELECT name, COUNT(*) as cnt, GROUP_CONCAT(id) as ids
        FROM products GROUP BY name HAVING cnt > 1
    """)
    dup_rows = cursor.fetchall()
    if dup_rows:
        dup_ids = []
        dup_sample = []
        for r in dup_rows:
            id_list = [int(x) for x in r["ids"].split(",")]
            keep_id = min(id_list)
            remove_ids = [x for x in id_list if x != keep_id]
            dup_ids.extend(remove_ids)
            dup_sample.append({
                "keep_id": keep_id,
                "remove_ids": remove_ids,
                "name": (r["name"] or "")[:60],
                "cnt": r["cnt"],
                "price": 0,
            })
        issues.append({
            "type": "duplicate_name",
            "label": "重复名称",
            "desc": f"完全相同的商品名称，共需去重 {len(dup_ids)} 条",
            "severity": "🔴 高",
            "affected_ids": dup_ids,
            "sample": dup_sample[:10],
        })

    # ---- 销量异常：整千/整万 ----
    cursor.execute(
        "SELECT id, name, sales FROM products WHERE sales > 0 AND (sales % 1000 = 0 OR sales % 10000 = 0) ORDER BY sales DESC"
    )
    rows = cursor.fetchall()
    if rows:
        issues.append({
            "type": "round_sales",
            "label": "销量为整千/整万",
            "desc": f"可能是淘宝模糊显示导致（如1万+），共 {len(rows)} 条",
            "severity": "⚠️ 中",
            "affected_ids": [r["id"] for r in rows],
            "sample": [{"id": r["id"], "name": (r["name"] or "")[:60], "price": 0, "sales": r["sales"]} for r in rows[:10]],
        })

    # ---- 店铺名缺失 ----
    cursor.execute("SELECT id, name, shop FROM products WHERE shop = '' OR shop = '店铺未知' OR shop IS NULL")
    rows = cursor.fetchall()
    if rows:
        issues.append({
            "type": "missing_shop",
            "label": "店铺名缺失",
            "desc": f"未能解析到店铺名称，共 {len(rows)} 条",
            "severity": "⚠️ 低",
            "affected_ids": [r["id"] for r in rows],
            "sample": [{"id": r["id"], "name": (r["name"] or "")[:60], "price": 0, "shop": r["shop"]} for r in rows[:10]],
        })

    conn.close()
    return issues, total, {}


def _summarize_issues(issues):
    summary = {}
    for iss in issues:
        summary[iss["type"]] = len(iss["affected_ids"])
    return summary


def run():
    st.markdown("""
    <div class="page-hero">
        <h1>🔒 数据安全监控</h1>
        <p>爬虫运行日志、频率限制测试、数据哈希演示与质量检查修复</p>
    </div>
    """, unsafe_allow_html=True)

    # ---- 初始化质量检查修复相关状态 ----
    if "quality_issues" not in st.session_state:
        st.session_state.quality_issues = []
    if "quality_total" not in st.session_state:
        st.session_state.quality_total = 0
    if "fix_confirm_type" not in st.session_state:
        st.session_state.fix_confirm_type = None

    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("📋 爬虫运行日志")
        logs = _load_crawl_logs()
        if logs:
            df_logs = pd.DataFrame(logs)

            level_filter = st.multiselect(
                "按级别筛选",
                options=["INFO", "WARNING", "ERROR"],
                default=["INFO", "WARNING", "ERROR"],
                key="log_level_filter",
            )
            filtered = df_logs[df_logs["级别"].isin(level_filter)]
            st.dataframe(filtered, width="stretch", hide_index=True, height=300)
        else:
            st.info("暂无爬虫日志，启动爬虫后将在此显示运行日志")

        st.subheader("⏱️ 频率限制测试（演示）")
        if "request_count" not in st.session_state:
            st.session_state.request_count = 0
            st.session_state.blocked = False
            st.session_state.last_request_time = 0

        col_btn, col_info = st.columns([1, 3])
        with col_btn:
            if st.button("发送请求", type="primary"):
                now_ts = time.time()
                elapsed = now_ts - st.session_state.last_request_time
                st.session_state.last_request_time = now_ts

                if elapsed < 2 and st.session_state.request_count >= 3:
                    st.session_state.blocked = True

                if st.session_state.blocked:
                    st.warning("🚫 请求被频率限制拦截！")
                else:
                    st.session_state.request_count += 1
                    st.success(f"✅ 第 {st.session_state.request_count} 次请求成功")

        with col_info:
            progress = min(st.session_state.request_count / 5, 1.0)
            st.progress(progress, text=f"请求配额: {st.session_state.request_count}/5")
            if st.session_state.blocked:
                if st.button("🔄 重置限制"):
                    st.session_state.request_count = 0
                    st.session_state.blocked = False
                    st.session_state.last_request_time = 0
                    st.rerun()

        st.caption(f"上次请求时间: {datetime.fromtimestamp(st.session_state.last_request_time).strftime('%H:%M:%S') if st.session_state.last_request_time else '无'}")

    with col_right:
        st.subheader("🔐 数据哈希演示")
        st.caption("对敏感数据做单向哈希，防止明文泄露")
        sample_data = ["张三的手机号13800138000", "李四的邮箱lisi@example.com",
                       "王五的地址北京市朝阳区100号", "产品A-订单号ORD20230101",
                       "用户ID: admin@company.com"]

        st.markdown("**原始数据**")
        for item in sample_data:
            st.code(item, language=None)

        st.markdown("**SHA-256 哈希后（不可逆）**")
        for item in sample_data:
            hashed = hashlib.sha256(item.encode("utf-8")).hexdigest()
            st.code(f"{hashed[:32]}...", language=None)

    st.markdown("---")
    st.subheader("🔍 数据质量检查")

    if st.button("🔄 执行质量检查", type="primary"):
        issues, total_count, _ = _check_data_quality()
        st.session_state.quality_issues = issues
        st.session_state.quality_total = total_count
        st.session_state.fix_confirm_type = None
        st.rerun()

    issues = st.session_state.quality_issues
    total_count = st.session_state.quality_total

    if not issues and total_count == 0:
        st.info("点击上方按钮开始检查数据质量")
        return

    col_total, col_status = st.columns([1, 3])
    with col_total:
        st.metric("数据库中商品总数", total_count)
    with col_status:
        if not issues:
            st.success("✅ 数据质量良好，未发现异常")
        else:
            summary = _summarize_issues(issues)
            parts = [f"{iss['label']}: {len(iss['affected_ids'])}条" for iss in issues]
            st.warning(f"发现 {len(issues)} 类问题 —— " + " | ".join(parts))

    if not issues:
        return

    # ---- 逐类展示问题并提供处理 ----
    for idx, iss in enumerate(issues):
        with st.expander(
            f"{iss['severity']} {iss['label']} —— {iss['desc']}",
            expanded=(iss["severity"] == "🔴 高"),
        ):
            if iss["sample"]:
                sample_df = pd.DataFrame(iss["sample"])
                st.dataframe(sample_df, width="stretch", hide_index=True, height=min(250, 40 * len(iss["sample"]) + 38))
                if len(iss["affected_ids"]) > len(iss["sample"]):
                    st.caption(f"…… 共 {len(iss['affected_ids'])} 条，以上仅显示前 {len(iss['sample'])} 条")

            # 根据问题类型提供处理操作
            confirm_key = f"fix_confirm_{iss['type']}"
            doing_key = f"fix_doing_{iss['type']}"

            if iss["type"] == "duplicate_name":
                st.markdown("**处理方式**：每组重名商品保留 ID 最小的那条，其余删除。")
                col_a, col_b = st.columns([1, 3])
                with col_a:
                    if st.button(f"🗑️ 去重 ({len(iss['affected_ids'])}条)", key=f"btn_dedup_{idx}", type="secondary"):
                        st.session_state.fix_confirm_type = iss["type"]
                        st.rerun()
            else:
                st.markdown(f"**处理方式**：删除这 {len(iss['affected_ids'])} 条问题记录。")
                col_a, col_b = st.columns([1, 3])
                with col_a:
                    if st.button(f"🗑️ 删除 ({len(iss['affected_ids'])}条)", key=f"btn_fix_{idx}", type="secondary"):
                        st.session_state.fix_confirm_type = iss["type"]
                        st.rerun()

            # ---- 确认对话框 ----
            if st.session_state.fix_confirm_type == iss["type"]:
                st.markdown("---")
                st.warning(f"⚠️ 确定要处理「{iss['label']}」的 {len(iss['affected_ids'])} 条记录吗？此操作不可撤销。")
                col_yes, col_no, col_gap = st.columns([1, 1, 3])
                with col_yes:
                    if st.button("✅ 确认", key=f"confirm_{idx}", type="primary"):
                        deleted = delete_products_batch(iss["affected_ids"])
                        st.success(f"已删除 {deleted} 条记录")
                        st.session_state.fix_confirm_type = None
                        # 刷新质量检查
                        issues2, total2, _ = _check_data_quality()
                        st.session_state.quality_issues = issues2
                        st.session_state.quality_total = total2
                        st.rerun()
                with col_no:
                    if st.button("取消", key=f"cancel_{idx}"):
                        st.session_state.fix_confirm_type = None
                        st.rerun()

    st.caption(f"检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
