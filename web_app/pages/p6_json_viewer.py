import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

import streamlit as st
import pandas as pd
import json
import glob
import plotly.express as px
import re


def _load_json_from_path(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def _flatten_json(data):
    if isinstance(data, list):
        records = []
        for item in data:
            if isinstance(item, dict):
                records.append(item)
            else:
                records.append({"value": item})
        return pd.DataFrame(records)
    elif isinstance(data, dict):
        return pd.DataFrame([data])
    return pd.DataFrame()


def _extract_numeric(value):
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"[\d.]+", str(value))
    if match:
        return float(match.group())
    return 0.0


def _get_exports_dir():
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
    return os.path.join(base, "exports")


def run():
    st.markdown("""
    <div class="page-hero">
        <h1>📄 JSON 数据可视化</h1>
        <p>上传或选择 JSON 文件，进行数据预览、筛选与图表分析</p>
    </div>
    """, unsafe_allow_html=True)

    exports_dir = _get_exports_dir()
    col_upload, col_select = st.columns(2)

    with col_upload:
        uploaded_file = st.file_uploader("上传 JSON 文件", type=["json"], key="json_uploader")

    with col_select:
        json_files = []
        if os.path.isdir(exports_dir):
            json_files = glob.glob(os.path.join(exports_dir, "*.json"))
        file_options = [os.path.basename(f) for f in json_files]
        file_options.insert(0, "--- 选择文件 ---")
        selected_file = st.selectbox("或从 exports/ 目录选择", options=file_options, key="json_selectbox")

    raw_data = None
    source_label = ""

    if uploaded_file is not None:
        try:
            raw_data = json.load(uploaded_file)
            source_label = f"上传: {uploaded_file.name}"
        except json.JSONDecodeError:
            st.error("JSON 解析失败，请检查文件格式")
            return

    if selected_file and selected_file != "--- 选择文件 ---":
        filepath = os.path.join(exports_dir, selected_file)
        try:
            raw_data = _load_json_from_path(filepath)
            source_label = f"本地: {selected_file}"
        except (json.JSONDecodeError, FileNotFoundError):
            st.error(f"文件读取失败: {selected_file}")
            return

    if raw_data is None:
        st.info("请上传 JSON 文件或从 exports/ 目录选择一个文件")
        return

    st.success(f"📂 数据源: {source_label}")

    df = _flatten_json(raw_data)
    if df.empty:
        st.warning("无法解析数据为表格格式")
        return

    st.subheader("📊 数据预览")
    st.dataframe(df, width="stretch", hide_index=True, height=350)

    col_dl_raw, col_dl_csv = st.columns(2)
    with col_dl_raw:
        st.download_button(
            label="⬇️ 下载原始 JSON",
            data=json.dumps(raw_data, ensure_ascii=False, indent=2),
            file_name="data_export.json",
            mime="application/json",
        )
    with col_dl_csv:
        csv_data = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label="⬇️ 导出 CSV",
            data=csv_data,
            file_name="data_export.csv",
            mime="text/csv",
        )

    has_price = any("price" in col.lower() for col in df.columns)
    price_col = None
    if has_price:
        for col in df.columns:
            if "price" in col.lower():
                price_col = col
                break

    has_name = any("name" in col.lower() for col in df.columns) or any("title" in col.lower() for col in df.columns)
    name_col = None
    if has_name:
        for col in df.columns:
            if "name" in col.lower() or "title" in col.lower():
                name_col = col
                break

    st.subheader("🔎 数据筛选")

    filter_applied = False
    filtered_df = df.copy()

    if price_col is not None:
        numeric_prices = df[price_col].apply(_extract_numeric)
        min_price = float(numeric_prices.min())
        max_price = float(numeric_prices.max()) + 1
        if max_price > min_price:
            price_range = st.slider(
                f"价格区间 ({price_col})",
                min_value=min_price,
                max_value=max_price,
                value=(min_price, max_price),
                step=max(1.0, (max_price - min_price) / 100),
                key="price_slider",
            )
            filtered_df = filtered_df[numeric_prices.between(price_range[0], price_range[1])]
            filter_applied = True

    if name_col is not None:
        names = sorted(df[name_col].dropna().unique().tolist())
        selected_names = st.multiselect("选择商品名称", options=names, key="name_multiselect")
        if selected_names:
            filtered_df = filtered_df[filtered_df[name_col].isin(selected_names)]
            filter_applied = True

    data_to_show = filtered_df if filter_applied else df
    st.dataframe(data_to_show, width="stretch", hide_index=True, height=300)
    st.caption(f"显示 {len(data_to_show)} / {len(df)} 条记录")

    if price_col is not None and len(data_to_show) > 0:
        st.subheader("📈 价格分布")
        chart_data = data_to_show.copy()
        chart_data["_price_num"] = chart_data[price_col].apply(_extract_numeric)
        fig = px.histogram(chart_data, x="_price_num", nbins=20, title="价格分布直方图",
                           labels={"_price_num": "价格"})
        st.plotly_chart(fig, width="stretch")

    st.subheader("💾 自定义保存路径")
    col_path, col_save = st.columns([3, 1])
    with col_path:
        save_path = st.text_input(
            "保存文件路径",
            value=os.path.join(exports_dir, "filtered_export.json"),
            key="save_path_input",
        )
    with col_save:
        if st.button("💾 保存", key="save_btn"):
            try:
                save_dir = os.path.dirname(save_path)
                if save_dir:
                    os.makedirs(save_dir, exist_ok=True)
                export_data = json.loads(data_to_show.to_json(orient="records", force_ascii=False))
                with open(save_path, "w", encoding="utf-8") as f:
                    json.dump(export_data, f, ensure_ascii=False, indent=2)
                st.success(f"已保存到: {save_path}")
            except Exception as e:
                st.error(f"保存失败: {e}")
