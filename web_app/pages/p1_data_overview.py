import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

import streamlit as st
import pandas as pd
from web_app.components.charts import pie_chart, histogram
from web_app.components.data_table import data_table
from utils.db import query_products


def run():
    st.markdown("""
    <div class="page-hero">
        <h1>📊 数据概览</h1>
        <p>全局商品数据摘要：价格分布、分类占比、关键指标一览</p>
    </div>
    """, unsafe_allow_html=True)

    rows = query_products(limit=1000)
    df = pd.DataFrame(rows)

    if df.empty:
        st.warning("暂无商品数据，请先启动爬虫采集数据。")
        return

    # 使用 app.py 中缓存的商品总数，避免重复查询
    total_count = st.session_state.get("db_product_count", len(df))

    df_valid = df[df["price"] > 0]

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("商品总数", f"{total_count:,}")
    with col2:
        st.metric("平均价格", f"¥{df_valid['price'].mean():,.2f}" if len(df_valid) > 0 else "¥0.00")
    with col3:
        st.metric("最高价格", f"¥{df_valid['price'].max():,.2f}" if len(df_valid) > 0 else "¥0.00")
    with col4:
        st.metric("最低价格", f"¥{df_valid['price'].min():,.2f}" if len(df_valid) > 0 else "¥0.00")

    st.markdown("<br>", unsafe_allow_html=True)

    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        cat_counts = df["category"].value_counts()
        fig_pie = pie_chart(
            labels=cat_counts.index.tolist(),
            values=cat_counts.values.tolist(),
            title="商品分类分布",
        )
        st.plotly_chart(fig_pie, width="stretch")

    with chart_col2:
        fig_hist = histogram(data=df, x="price", title="商品价格分布", nbins=30)
        st.plotly_chart(fig_hist, width="stretch")

    st.markdown("---")

    col_dl1, col_dl2, col_dl3 = st.columns([1, 1, 3])
    with col_dl1:
        csv = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button("📥 下载 CSV", data=csv, file_name="taobao_products.csv", mime="text/csv")
    with col_dl2:
        json_str = df.to_json(orient="records", force_ascii=False, indent=2)
        st.download_button("📥 下载 JSON", data=json_str, file_name="taobao_products.json", mime="application/json")
    with col_dl3:
        st.caption(f"共 {len(df)} 条记录可供导出")

    st.subheader("商品明细表")
    data_table(df, height=500)
