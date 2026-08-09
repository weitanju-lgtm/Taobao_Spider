import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

import streamlit as st
import pandas as pd
from web_app.components.charts import box_plot, scatter_plot
from utils.db import query_products


def run():
    st.markdown("""
    <div class="page-hero">
        <h1>📈 竞品分析</h1>
        <p>按类别筛选商品，对比品牌价格区间与销量分布</p>
    </div>
    """, unsafe_allow_html=True)

    rows = query_products(limit=2000)
    df = pd.DataFrame(rows)

    if df.empty:
        st.warning("暂无商品数据，请先启动爬虫采集数据。")
        return

    categories = sorted(df["category"].unique().tolist())
    selected_category = st.selectbox("选择商品类别", categories)

    cat_df = df[df["category"] == selected_category].copy()

    if cat_df.empty:
        st.warning(f"类别「{selected_category}」下暂无商品。")
        return

    st.metric(f"「{selected_category}」商品数", len(cat_df))

    st.markdown("---")
    st.subheader("品牌对比分析")

    brand_stats = cat_df.groupby("brand").agg(
        平均价格=("price", "mean"),
        最低价格=("price", "min"),
        最高价格=("price", "max"),
        总销量=("sales", "sum"),
        商品数=("name", "count"),
    ).round(2).sort_values("商品数", ascending=False)

    st.dataframe(brand_stats, width="stretch")

    st.markdown("---")

    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        st.subheader("各品牌价格分布")
        top_brands = brand_stats.head(8).index.tolist()
        box_df = cat_df[cat_df["brand"].isin(top_brands)]
        if not box_df.empty:
            fig_box = box_plot(
                data=box_df,
                x="brand",
                y="price",
                title="品牌价格箱线图",
            )
            st.plotly_chart(fig_box, width="stretch")
        else:
            st.info("数据不足，无法绘制箱线图。")

    with chart_col2:
        st.subheader("价格 vs 销量")
        fig_scatter = scatter_plot(
            data=cat_df,
            x="price",
            y="sales",
            color="brand",
            hover_data=["name", "shop"],
            title="价格与销量散点图",
        )
        st.plotly_chart(fig_scatter, width="stretch")
