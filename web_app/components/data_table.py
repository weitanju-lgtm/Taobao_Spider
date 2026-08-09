import streamlit as st
import pandas as pd


def data_table(df, height=400, width="stretch"):
    if df.empty:
        st.info("暂无数据")
        return
    display_cols = [c for c in df.columns if c not in ("id",)]
    display_df = df[display_cols] if display_cols else df
    st.dataframe(
        display_df,
        width=width,
        height=height,
        hide_index=True,
    )
