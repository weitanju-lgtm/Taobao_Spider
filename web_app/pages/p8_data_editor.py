import sys
import os
import importlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

import streamlit as st
import pandas as pd
import utils.db as _db_mod


def _get_db():
    importlib.reload(_db_mod)
    return _db_mod


def _refresh_products():
    db = _get_db()
    rows = db.query_products(limit=500)
    st.session_state.products_data = rows


def run():
    db = _get_db()

    st.markdown("""
    <div class="page-hero">
        <h1>✏️ 数据管理</h1>
        <p>查看、编辑、删除已爬取的商品数据，支持单条与批量操作</p>
    </div>
    """, unsafe_allow_html=True)

    if "products_data" not in st.session_state:
        st.session_state.products_data = []
    if "edit_mode" not in st.session_state:
        st.session_state.edit_mode = False
    if "edit_product_id" not in st.session_state:
        st.session_state.edit_product_id = None
    if "confirm_delete" not in st.session_state:
        st.session_state.confirm_delete = None
    if "confirm_batch_delete" not in st.session_state:
        st.session_state.confirm_batch_delete = False
    if "batch_selected_ids" not in st.session_state:
        st.session_state.batch_selected_ids = []

    col_refresh, col_count = st.columns([1, 3])
    with col_refresh:
        if st.button("🔄 刷新数据"):
            _refresh_products()
            st.rerun()
    with col_count:
        if st.session_state.products_data:
            st.caption(f"共 {len(st.session_state.products_data)} 条记录")

    if not st.session_state.products_data:
        _refresh_products()

    rows = st.session_state.products_data
    if not rows:
        st.info("暂无数据，请先启动爬虫采集商品")
        return

    df = pd.DataFrame(rows)
    display_cols = ["id", "name", "price", "sales", "shop", "location",
                    "keyword", "brand", "category", "crawl_time"]
    avail_cols = [c for c in display_cols if c in df.columns]

    st.subheader("📊 商品列表")
    product_ids = [r["id"] for r in rows]
    name_map = {r["id"]: f"[{r['id']}] {r['name'][:60]}" for r in rows}

    col_sel, col_act = st.columns([3, 1])
    with col_sel:
        selected_id = st.selectbox(
            "选择商品（可输入 ID 或名称搜索）",
            options=product_ids,
            format_func=lambda x: name_map.get(x, str(x)),
            key="product_selector",
        )
    with col_act:
        st.caption("")

    btn_col1, btn_col2, btn_col3 = st.columns(3)
    with btn_col1:
        if st.button("✏️ 编辑此商品", type="primary", disabled=st.session_state.confirm_batch_delete):
            st.session_state.edit_mode = True
            st.session_state.edit_product_id = selected_id
            st.session_state.confirm_delete = None
            st.rerun()
    with btn_col2:
        if st.button("🗑️ 删除此商品", type="secondary", disabled=st.session_state.confirm_batch_delete):
            st.session_state.confirm_delete = selected_id
            st.session_state.edit_mode = False
            st.session_state.edit_product_id = None
            st.rerun()
    with btn_col3:
        if st.button("❌ 取消操作", disabled=st.session_state.confirm_batch_delete):
            st.session_state.edit_mode = False
            st.session_state.edit_product_id = None
            st.session_state.confirm_delete = None
            st.session_state.confirm_batch_delete = False
            st.session_state.batch_selected_ids = []
            st.rerun()

    # ---- 批量操作 ----
    st.markdown("---")
    st.subheader("📦 批量操作")
    batch_ids = st.multiselect(
        "勾选要批量操作的商品",
        options=product_ids,
        format_func=lambda x: name_map.get(x, str(x)),
        key="batch_multiselect",
    )

    col_batch1, col_batch2 = st.columns([1, 4])
    with col_batch1:
        if st.button("🗑️ 批量删除", type="secondary", disabled=len(batch_ids) == 0):
            st.session_state.confirm_batch_delete = True
            st.session_state.batch_selected_ids = batch_ids
            st.session_state.edit_mode = False
            st.session_state.confirm_delete = None
            st.rerun()
    with col_batch2:
        if batch_ids:
            st.caption(f"已选 {len(batch_ids)} 件商品")

    # ---- 批量删除确认 ----
    if st.session_state.confirm_batch_delete and st.session_state.batch_selected_ids:
        ids_to_delete = st.session_state.batch_selected_ids
        st.markdown("---")
        st.warning(
            f"⚠️ 确定要批量删除 **{len(ids_to_delete)}** 件商品吗？"
            f"（ID: {', '.join(str(i) for i in ids_to_delete[:10])}"
            f"{'...' if len(ids_to_delete) > 10 else ''}）\n\n此操作不可撤销。"
        )
        col_yes2, col_no2 = st.columns([1, 3])
        with col_yes2:
            if st.button("✅ 确认批量删除", type="primary"):
                deleted = db.delete_products_batch(ids_to_delete)
                st.success(f"已删除 {deleted} 件商品")
                _refresh_products()
                st.session_state.confirm_batch_delete = False
                st.session_state.batch_selected_ids = []
                st.rerun()
        with col_no2:
            if st.button("取消批量删除"):
                st.session_state.confirm_batch_delete = False
                st.session_state.batch_selected_ids = []
                st.rerun()

    # ---- 编辑模式 ----
    if st.session_state.edit_mode and st.session_state.edit_product_id:
        pid = st.session_state.edit_product_id
        product = db.get_product_by_id(pid)
        if not product:
            st.error(f"商品 ID={pid} 不存在")
        else:
            st.markdown("---")
            st.subheader(f"✏️ 编辑商品 ID={pid}")

            col1, col2 = st.columns(2)
            with col1:
                new_name = st.text_input("商品名称", value=product["name"] or "")
                new_price = st.number_input("价格", value=float(product["price"] or 0), step=0.01, format="%.2f")
                new_sales = st.number_input("销量", value=int(product["sales"] or 0), step=1)
                new_shop = st.text_input("店铺", value=product["shop"] or "")
                new_location = st.text_input("所在地", value=product["location"] or "")
            with col2:
                new_keyword = st.text_input("搜索关键词", value=product["keyword"] or "")
                new_brand = st.text_input("品牌", value=product["brand"] or "")
                new_category = st.text_input("分类", value=product["category"] or "")

            col_save, col_cancel = st.columns([1, 3])
            with col_save:
                if st.button("💾 保存修改", type="primary"):
                    ok = db.update_product(
                        pid,
                        name=new_name.strip() if new_name else None,
                        price=new_price,
                        sales=new_sales,
                        shop=new_shop.strip() if new_shop else None,
                        location=new_location.strip() if new_location else None,
                        keyword=new_keyword.strip() if new_keyword else None,
                        brand=new_brand.strip() if new_brand else None,
                        category=new_category.strip() if new_category else None,
                    )
                    if ok:
                        st.success("保存成功")
                        _refresh_products()
                        st.session_state.edit_mode = False
                        st.session_state.edit_product_id = None
                        st.rerun()
                    else:
                        st.error("保存失败")
            with col_cancel:
                if st.button("取消编辑"):
                    st.session_state.edit_mode = False
                    st.session_state.edit_product_id = None
                    st.rerun()

    # ---- 删除确认 ----
    if st.session_state.confirm_delete:
        pid = st.session_state.confirm_delete
        product = db.get_product_by_id(pid)
        product_name = product["name"] if product else "未知"
        st.markdown("---")
        st.warning(f"⚠️ 确定要删除商品 **[{pid}] {product_name[:80]}** 吗？此操作不可撤销。")
        col_yes, col_no = st.columns([1, 3])
        with col_yes:
            if st.button("✅ 确认删除", type="primary"):
                if db.delete_product(pid):
                    st.success(f"已删除商品 ID={pid}")
                    _refresh_products()
                    st.session_state.confirm_delete = None
                    st.rerun()
                else:
                    st.error("删除失败")
        with col_no:
            if st.button("取消"):
                st.session_state.confirm_delete = None
                st.rerun()

    # ---- 底部数据表 ----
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

    st.dataframe(
        df[avail_cols],
        width="stretch",
        hide_index=True,
        height=400,
        column_config={
            "id": st.column_config.NumberColumn("ID", width="small"),
            "name": st.column_config.TextColumn("商品名称", width="large"),
            "price": st.column_config.NumberColumn("价格", format="%.2f"),
            "sales": st.column_config.NumberColumn("销量"),
            "shop": "店铺",
            "location": "所在地",
            "keyword": "关键词",
            "brand": "品牌",
            "category": "分类",
            "crawl_time": "采集时间",
        },
    )
