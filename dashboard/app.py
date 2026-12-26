import streamlit as st
import pandas as pd
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus
from datetime import date
import plotly.express as px



def get_selected_plotly_value(chart_event, field="x"):
    """Safely read the first selected Plotly point value."""
    try:
        points = chart_event.selection.points
        if points:
            point = points[0]
            if field in point:
                return point[field]
            custom_data = point.get("customdata")
            if custom_data:
                return custom_data[0]
    except (AttributeError, KeyError, TypeError, IndexError):
        pass
    return None


def show_selectable_dataframe(df, key, height=300):
    """Display a table whose selected row can be opened for deeper analysis."""
    if df is None or df.empty:
        st.info("No detail rows are available for this selection.")
        return None
    widget_key = f"{key}_{start_date}_{end_date}"
    event = st.dataframe(
        df, use_container_width=True, hide_index=True, height=height,
        on_select="rerun", selection_mode="single-row", key=widget_key
    )
    selected_rows = []
    try:
        selected_rows = event.selection.rows
    except (AttributeError, TypeError):
        pass
    if selected_rows:
        row_index = int(selected_rows[0])
        if 0 <= row_index < len(df):
            selected_record = df.iloc[row_index].to_dict()
            st.caption("A row is selected. Open it to inspect the related orders, products and sellers.")
            if st.button("🔍 View Details", key=f"{widget_key}_view_details", type="primary"):
                return selected_record
    return None


def show_multi_select_dataframe(df, key, height=300):
    """Display a table that supports selecting multiple rows for combined analysis."""
    if df is None or df.empty:
        st.info("No detail rows are available for this selection.")
        return []
    widget_key = f"{key}_{start_date}_{end_date}"
    event = st.dataframe(
        df, use_container_width=True, hide_index=True, height=height,
        on_select="rerun", selection_mode="multi-row", key=widget_key
    )
    selected_records = []
    try:
        selected_rows = event.selection.rows
        selected_records = [
            df.iloc[int(row_index)].to_dict()
            for row_index in selected_rows
            if 0 <= int(row_index) < len(df)
        ]
    except (AttributeError, TypeError, ValueError, IndexError):
        selected_records = []
    if selected_records:
        st.caption(f"{len(selected_records)} row(s) selected. Selections from different tables will be combined.")
    return selected_records



def _reset_order_delivery_filter_state():
    """Clear staged and applied Order & Delivery filters before the next rerun."""
    reset_keys = [
        "od_filter_purchase_from", "od_filter_purchase_to",
        "od_filter_estimated_from", "od_filter_estimated_to",
        "od_filter_actual_from", "od_filter_actual_to",
        "od_filter_order_status", "od_filter_delivery_status", "od_filter_delivery_days",
        "od_filter_delivery_bounds", "od_filter_customer_state", "od_filter_customer_city",
        "od_filter_seller_state", "od_filter_seller_city", "od_filter_category",
        "od_filter_seller_id", "od_filter_product_id",
    ]
    for key in reset_keys:
        st.session_state.pop(key, None)
    st.session_state["od_applied_filters"] = {}
    st.session_state["od_filters_applied"] = False


def render_order_delivery_filter_panel(start_date, end_date):
    """Render an optional, independent Order & Delivery filter panel."""
    with st.expander("🔎 Order & Delivery Filters (click to open)", expanded=False):
        st.caption(
            "These filters work independently of chart selections and View Details. "
            "Choose filters, then click Search to load matching records for the global date range."
        )

        with engine.connect() as filter_conn:
            options_df = pd.read_sql(text("""
                SELECT DISTINCT
                    o.order_status,
                    o.delivery_status,
                    c.customer_state,
                    c.customer_city,
                    s.seller_state,
                    s.seller_city,
                    oi.seller_id,
                    oi.product_id,
                    COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') AS product_category
                FROM olist_orders_dataset o
                LEFT JOIN olist_customers_dataset c ON o.customer_id = c.customer_id
                LEFT JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
                LEFT JOIN olist_products_dataset p ON oi.product_id = p.product_id
                LEFT JOIN product_category_name_translation t
                    ON p.product_category_name = t.product_category_name
                LEFT JOIN olist_sellers_dataset s ON oi.seller_id = s.seller_id
                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """), filter_conn, params={"start_date": start_date, "end_date": end_date})
            bounds = filter_conn.execute(text("""
                SELECT MIN(delivery_days), MAX(delivery_days)
                FROM olist_orders_dataset
                WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                  AND delivery_days IS NOT NULL
            """), {"start_date": start_date, "end_date": end_date}).fetchone()

        def options(column):
            if column not in options_df.columns:
                return []
            return sorted(options_df[column].dropna().astype(str).unique().tolist())

        with st.form("od_filter_form", clear_on_submit=False):
            date_cols = st.columns(3)
            date_specs = [
                ("Purchase date", "purchase"),
                ("Estimated delivery date", "estimated"),
                ("Actual delivery date", "actual"),
            ]
            for col, (label, suffix) in zip(date_cols, date_specs):
                with col:
                    st.markdown(f"**{label}**")
                    from_col, to_col = st.columns(2)
                    with from_col:
                        st.date_input("From", value=None, key=f"od_filter_{suffix}_from",
                                      help="Optional lower date limit")
                    with to_col:
                        st.date_input("To", value=None, key=f"od_filter_{suffix}_to",
                                      help="Optional upper date limit")

            status_cols = st.columns(3)
            with status_cols[0]:
                st.multiselect("Order status", options("order_status"), key="od_filter_order_status")
            with status_cols[1]:
                st.multiselect("Delivery status", options("delivery_status"), key="od_filter_delivery_status")
            with status_cols[2]:
                if bounds and bounds[0] is not None and bounds[1] is not None:
                    min_days, max_days = int(bounds[0]), int(bounds[1])
                    st.session_state["od_filter_delivery_bounds"] = (min_days, max_days)
                    if min_days < max_days:
                        st.slider("Delivery days", min_value=min_days, max_value=max_days,
                                  value=(min_days, max_days), key="od_filter_delivery_days")
                    else:
                        st.caption(f"Delivery days: {min_days}")
                        st.session_state["od_filter_delivery_days"] = (min_days, max_days)
                else:
                    st.session_state["od_filter_delivery_bounds"] = None
                    st.caption("Delivery days: no values available")

            location_cols = st.columns(4)
            with location_cols[0]:
                st.multiselect("Customer state", options("customer_state"), key="od_filter_customer_state")
            with location_cols[1]:
                st.multiselect("Customer city", options("customer_city"), key="od_filter_customer_city")
            with location_cols[2]:
                st.multiselect("Seller state", options("seller_state"), key="od_filter_seller_state")
            with location_cols[3]:
                st.multiselect("Seller city", options("seller_city"), key="od_filter_seller_city")

            st.multiselect("English product category", options("product_category"), key="od_filter_category")

            id_filter_cols = st.columns(2)
            with id_filter_cols[0]:
                st.multiselect(
                    "Seller ID",
                    options("seller_id"),
                    key="od_filter_seller_id",
                    help="Search and select one or more seller IDs."
                )
            with id_filter_cols[1]:
                st.multiselect(
                    "Product ID",
                    options("product_id"),
                    key="od_filter_product_id",
                    help="Search and select one or more product IDs."
                )

            search_clicked = st.form_submit_button(
                "🔎 Search / Apply Filters", type="primary", use_container_width=False
            )

        reset_col, status_col = st.columns([1, 3])
        with reset_col:
            st.button(
                "↩️ Reset Order & Delivery Filters", key="od_filter_reset",
                on_click=_reset_order_delivery_filter_state
            )
        with status_col:
            if st.session_state.get("od_filters_applied", False):
                active_count = sum(
                    bool(v) for v in st.session_state.get("od_applied_filters", {}).values()
                )
                st.caption(
                    f"Search applied: {active_count} filter selections. "
                    "Change selections and click Search to refresh the results."
                )
            else:
                st.caption(
                    "No filter search has been run. Open this panel whenever you need "
                    "an independent order and delivery record search."
                )

    if search_clicked:
        filter_keys = [
            "purchase_from", "purchase_to", "estimated_from", "estimated_to",
            "actual_from", "actual_to", "order_status", "delivery_status",
            "delivery_days", "customer_state", "customer_city", "seller_state",
            "seller_city", "category", "seller_id", "product_id",
        ]
        st.session_state["od_applied_filters"] = {
            key: st.session_state.get(f"od_filter_{key}")
            for key in filter_keys
        }
        st.session_state["od_filters_applied"] = True


def render_order_level_details(filters, start_date, end_date, section_title="In-depth Order Details", enable_order_delivery_filters=False, render_visuals=False, max_rows=500):
    """Show order/item-level records for the selected row using parameterized filters."""
    allowed_filters = {
        "month": ("DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m')", "="),
        "order_status": ("o.order_status", "="),
        "delivery_status": ("o.delivery_status", "="),
        "customer_state": ("c.customer_state", "="),
        "customer_city": ("c.customer_city", "="),
        "category": ("COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown')", "="),
        "seller_id": ("oi.seller_id", "="),
        "product_id": ("oi.product_id", "="),
        # Payment selection is matched against individual payment records below,
        # not against the aggregated display string.
        "payment_type": (None, "PAYMENT_IN"),
        "review_score": ("rev.review_scores", "LIKE"),
    }
    conditions = [
        "o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)"
    ]
    query_params = {"start_date": start_date, "end_date": end_date}
    for key, value in (filters or {}).items():
        if key not in allowed_filters or value is None:
            continue
        expression, operator = allowed_filters[key]
        values = value if isinstance(value, (list, tuple, set)) else [value]
        values = [v for v in values if v is not None and not (isinstance(v, float) and pd.isna(v))]
        if not values:
            continue
        if operator == "PAYMENT_IN":
            placeholders = []
            for idx, selected_value in enumerate(values):
                param_name = f"filter_{key}_{idx}"
                placeholders.append(f":{param_name}")
                query_params[param_name] = str(selected_value)
            conditions.append(
                "EXISTS (SELECT 1 FROM olist_order_payments_dataset pay_filter "
                "WHERE pay_filter.order_id = o.order_id "
                f"AND pay_filter.payment_type IN ({', '.join(placeholders)}))"
            )
        elif operator == "LIKE":
            like_parts = []
            for idx, selected_value in enumerate(values):
                param_name = f"filter_{key}_{idx}"
                like_parts.append(f"{expression} LIKE :{param_name}")
                query_params[param_name] = f"%{str(selected_value)}%"
            conditions.append("(" + " OR ".join(like_parts) + ")")
        elif len(values) > 1:
            placeholders = []
            for idx, selected_value in enumerate(values):
                param_name = f"filter_{key}_{idx}"
                placeholders.append(f":{param_name}")
                query_params[param_name] = selected_value
            conditions.append(f"{expression} IN ({', '.join(placeholders)})")
        else:
            param_name = f"filter_{key}"
            conditions.append(f"{expression} = :{param_name}")
            query_params[param_name] = values[0]

    # The Order & Delivery filter panel is rendered once on the module page.
    # Its widget values are reused here, so opening a drill-down is not required to see the filters.
    if enable_order_delivery_filters:
        applied = st.session_state.get("od_applied_filters", {}) if st.session_state.get("od_filters_applied", False) else {}
        date_filter_specs = [
            ("purchase", "o.order_purchase_timestamp"),
            ("estimated", "o.order_estimated_delivery_date"),
            ("actual", "o.order_delivered_customer_date"),
        ]
        for suffix, sql_column in date_filter_specs:
            selected_start = applied.get(f"{suffix}_from")
            selected_end = applied.get(f"{suffix}_to")

            # Purchase timestamp is indexed. Compare the raw DATETIME column
            # so MySQL can use the purchase-time index efficiently.
            if suffix == "purchase":
                if selected_start and selected_end:
                    range_start = min(selected_start, selected_end)
                    range_end = max(selected_start, selected_end)
                    conditions.append(
                        f"{sql_column} >= :od_{suffix}_start "
                        f"AND {sql_column} < DATE_ADD(:od_{suffix}_end, INTERVAL 1 DAY)"
                    )
                    query_params[f"od_{suffix}_start"] = range_start
                    query_params[f"od_{suffix}_end"] = range_end
                elif selected_start:
                    conditions.append(f"{sql_column} >= :od_{suffix}_start")
                    query_params[f"od_{suffix}_start"] = selected_start
                elif selected_end:
                    conditions.append(
                        f"{sql_column} < DATE_ADD(:od_{suffix}_end, INTERVAL 1 DAY)"
                    )
                    query_params[f"od_{suffix}_end"] = selected_end
            else:
                # Estimated/actual delivery columns retain their existing
                # date handling because they may be stored as TEXT.
                if selected_start and selected_end:
                    conditions.append(f"DATE({sql_column}) BETWEEN :od_{suffix}_start AND :od_{suffix}_end")
                    query_params[f"od_{suffix}_start"] = min(selected_start, selected_end)
                    query_params[f"od_{suffix}_end"] = max(selected_start, selected_end)
                elif selected_start:
                    conditions.append(f"DATE({sql_column}) >= :od_{suffix}_start")
                    query_params[f"od_{suffix}_start"] = selected_start
                elif selected_end:
                    conditions.append(f"DATE({sql_column}) <= :od_{suffix}_end")
                    query_params[f"od_{suffix}_end"] = selected_end

        multi_filter_specs = [
            ("order_status", "o.order_status", "od_order_status"),
            ("delivery_status", "o.delivery_status", "od_delivery_status"),
            ("customer_state", "c.customer_state", "od_customer_state"),
            ("customer_city", "c.customer_city", "od_customer_city"),
            ("seller_state", "s.seller_state", "od_seller_state"),
            ("seller_city", "s.seller_city", "od_seller_city"),
            ("category", "COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown')", "od_category"),
            ("seller_id", "oi.seller_id", "od_seller_id"),
            ("product_id", "oi.product_id", "od_product_id"),
        ]
        for state_key, expression, param_prefix in multi_filter_specs:
            selected_values = applied.get(state_key, []) or []
            if selected_values:
                placeholders = []
                for idx, selected_value in enumerate(selected_values):
                    param_name = f"{param_prefix}_{idx}"
                    placeholders.append(f":{param_name}")
                    query_params[param_name] = selected_value
                conditions.append(f"{expression} IN ({', '.join(placeholders)})")

        chosen_delivery_days = applied.get("delivery_days")
        delivery_bounds = st.session_state.get("od_filter_delivery_bounds")
        if chosen_delivery_days and delivery_bounds and tuple(chosen_delivery_days) != tuple(delivery_bounds):
            conditions.append("o.delivery_days BETWEEN :od_delivery_days_min AND :od_delivery_days_max")
            query_params["od_delivery_days_min"] = chosen_delivery_days[0]
            query_params["od_delivery_days_max"] = chosen_delivery_days[1]

    where_clause = " AND ".join(conditions)

    # If a payment method was selected, display only the selected method(s)
    # in the result table. Orders may contain multiple payment records, so
    # an order can match boleto while also having a credit-card payment.
    payment_display_values = filters.get("payment_type", []) if filters else []
    if not isinstance(payment_display_values, (list, tuple, set)):
        payment_display_values = [payment_display_values]
    payment_display_values = [v for v in payment_display_values if v is not None]
    if payment_display_values:
        payment_display_placeholders = []
        for idx, selected_value in enumerate(payment_display_values):
            param_name = f"filter_payment_type_{idx}"
            payment_display_placeholders.append(f":{param_name}")
            query_params[param_name] = str(selected_value)
        payment_subquery = f"""
            SELECT order_id,
                   GROUP_CONCAT(DISTINCT payment_type ORDER BY payment_type SEPARATOR ', ') AS payment_methods
            FROM olist_order_payments_dataset
            WHERE payment_type IN ({', '.join(payment_display_placeholders)})
            GROUP BY order_id
        """
    else:
        payment_subquery = """
            SELECT order_id,
                   GROUP_CONCAT(DISTINCT payment_type ORDER BY payment_type SEPARATOR ', ') AS payment_methods
            FROM olist_order_payments_dataset
            GROUP BY order_id
        """

    detail_limit_clause = f"LIMIT {int(max_rows)}" if max_rows is not None else ""
    detail_sql = f"""
        SELECT
            o.order_id,
            DATE(o.order_purchase_timestamp) AS purchase_date,
            DATE(o.order_estimated_delivery_date) AS estimated_delivery_date,
            DATE(o.order_delivered_customer_date) AS actual_delivery_date,
            o.order_status,
            o.delivery_status,
            o.delivery_days,
            o.delivery_delay_days,
            c.customer_city,
            c.customer_state,
            oi.product_id,
            COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') AS product_category,
            oi.seller_id,
            s.seller_city,
            s.seller_state,
            ROUND(oi.price, 2) AS item_price,
            pay.payment_methods,
            rev.average_review
        FROM olist_orders_dataset o
        LEFT JOIN olist_customers_dataset c ON o.customer_id = c.customer_id
        LEFT JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
        LEFT JOIN olist_products_dataset p ON oi.product_id = p.product_id
        LEFT JOIN product_category_name_translation t ON p.product_category_name = t.product_category_name
        LEFT JOIN olist_sellers_dataset s ON oi.seller_id = s.seller_id
        LEFT JOIN ({payment_subquery}) pay ON o.order_id = pay.order_id
        LEFT JOIN (
            SELECT order_id, ROUND(AVG(review_score), 2) AS average_review,
                   GROUP_CONCAT(DISTINCT review_score) AS review_scores
            FROM olist_order_reviews_dataset GROUP BY order_id
        ) rev ON o.order_id = rev.order_id
        WHERE {where_clause}
        ORDER BY o.order_purchase_timestamp DESC, o.order_id
        {detail_limit_clause}
    """
    summary_sql = f"""
        SELECT
            COUNT(DISTINCT o.order_id) AS matching_orders,
            COUNT(oi.order_id) AS order_items,
            ROUND(AVG(rev.average_review), 2) AS average_review
        FROM olist_orders_dataset o
        LEFT JOIN olist_customers_dataset c ON o.customer_id = c.customer_id
        LEFT JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
        LEFT JOIN olist_products_dataset p ON oi.product_id = p.product_id
        LEFT JOIN product_category_name_translation t ON p.product_category_name = t.product_category_name
        LEFT JOIN olist_sellers_dataset s ON oi.seller_id = s.seller_id
        LEFT JOIN ({payment_subquery}) pay ON o.order_id = pay.order_id
        LEFT JOIN (
            SELECT order_id, ROUND(AVG(review_score), 2) AS average_review,
                   GROUP_CONCAT(DISTINCT review_score) AS review_scores
            FROM olist_order_reviews_dataset GROUP BY order_id
        ) rev ON o.order_id = rev.order_id
        WHERE {where_clause}
    """

    st.divider()
    st.subheader(f"📋 {section_title}")
    with engine.connect() as conn:
        summary_df = pd.read_sql(text(summary_sql), conn, params=query_params)
        detail_df = pd.read_sql(text(detail_sql), conn, params=query_params)

    summary = summary_df.iloc[0] if not summary_df.empty else {}
    matching_orders = int(summary.get("matching_orders", 0) or 0)
    total_order_items = int(summary.get("order_items", 0) or 0)
    average_review = summary.get("average_review")

    d1, d2, d3 = st.columns(3)
    d1.metric("Matching Orders", f"{matching_orders:,}")
    d2.metric("Order Items", f"{total_order_items:,}")
    d3.metric("Average Review", f"{float(average_review):.2f} / 5" if pd.notna(average_review) else "N/A")

    # Optional visual summary for the Executive Overview monthly drill-down.
    # Every chart reuses the exact same WHERE clause and parameters as the
    # selected category/state result, so charts and table stay consistent.
    if render_visuals:
        st.markdown("### 📊 Visual Business Summary")
        chart_joins = f"""
            FROM olist_orders_dataset o
            LEFT JOIN olist_customers_dataset c ON o.customer_id = c.customer_id
            LEFT JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
            LEFT JOIN olist_products_dataset p ON oi.product_id = p.product_id
            LEFT JOIN product_category_name_translation t ON p.product_category_name = t.product_category_name
            LEFT JOIN olist_sellers_dataset s ON oi.seller_id = s.seller_id
            LEFT JOIN ({payment_subquery}) pay ON o.order_id = pay.order_id
            LEFT JOIN (
                SELECT order_id, ROUND(AVG(review_score), 2) AS average_review,
                       GROUP_CONCAT(DISTINCT review_score) AS review_scores
                FROM olist_order_reviews_dataset GROUP BY order_id
            ) rev ON o.order_id = rev.order_id
        """
        with engine.connect() as conn:
            order_status_chart_df = pd.read_sql(
                text(f"""
                    SELECT COALESCE(o.order_status, 'Unknown') AS order_status,
                           COUNT(DISTINCT o.order_id) AS orders
                    {chart_joins}
                    WHERE {where_clause}
                    GROUP BY COALESCE(o.order_status, 'Unknown')
                    ORDER BY orders DESC
                """), conn, params=query_params
            )
            category_chart_df = pd.read_sql(
                text(f"""
                    SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') AS category,
                           ROUND(SUM(oi.price), 2) AS revenue
                    {chart_joins}
                    WHERE {where_clause}
                    GROUP BY COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown')
                    ORDER BY revenue DESC
                    LIMIT 10
                """), conn, params=query_params
            )
            state_chart_df = pd.read_sql(
                text(f"""
                    SELECT COALESCE(c.customer_state, 'Unknown') AS customer_state,
                           COUNT(DISTINCT o.order_id) AS orders
                    {chart_joins}
                    WHERE {where_clause}
                    GROUP BY COALESCE(c.customer_state, 'Unknown')
                    ORDER BY orders DESC
                    LIMIT 10
                """), conn, params=query_params
            )
            delivery_chart_df = pd.read_sql(
                text(f"""
                    SELECT COALESCE(o.delivery_status, 'Unknown') AS delivery_status,
                           COUNT(DISTINCT o.order_id) AS orders
                    {chart_joins}
                    WHERE {where_clause}
                    GROUP BY COALESCE(o.delivery_status, 'Unknown')
                    ORDER BY orders DESC
                """), conn, params=query_params
            )

            # Seller ranking: the Olist seller table has no seller-name field,
            # so use city/state as the readable label and retain full ID in hover.
            top_sellers_chart_df = pd.read_sql(
                text(f"""
                    SELECT
                        oi.seller_id,
                        COALESCE(s.seller_city, 'Unknown') AS seller_city,
                        COALESCE(s.seller_state, 'Unknown') AS seller_state,
                        COUNT(DISTINCT o.order_id) AS orders,
                        COUNT(*) AS order_items
                    {chart_joins}
                    WHERE {where_clause}
                      AND oi.seller_id IS NOT NULL
                    GROUP BY oi.seller_id, s.seller_city, s.seller_state
                    ORDER BY orders DESC, order_items DESC
                    LIMIT 10
                """), conn, params=query_params
            )

            # Olist has product IDs and category mappings, but no standard
            # human-readable product-name column.
            top_products_chart_df = pd.read_sql(
                text(f"""
                    SELECT
                        oi.product_id,
                        COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') AS category,
                        COUNT(DISTINCT o.order_id) AS orders,
                        COUNT(*) AS order_items,
                        ROUND(SUM(oi.price), 2) AS revenue
                    {chart_joins}
                    WHERE {where_clause}
                      AND oi.product_id IS NOT NULL
                    GROUP BY oi.product_id,
                             COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown')
                    ORDER BY orders DESC, revenue DESC
                    LIMIT 10
                """), conn, params=query_params
            )

            top_categories_orders_df = pd.read_sql(
                text(f"""
                    SELECT
                        COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') AS category,
                        COUNT(DISTINCT o.order_id) AS orders,
                        COUNT(*) AS order_items
                    {chart_joins}
                    WHERE {where_clause}
                    GROUP BY COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown')
                    ORDER BY orders DESC
                    LIMIT 10
                """), conn, params=query_params
            )

            delivery_days_chart_df = pd.read_sql(
                text(f"""
                    SELECT
                        CASE
                            WHEN o.delivery_days IS NULL THEN 'Not delivered / unavailable'
                            WHEN o.delivery_days <= 2 THEN '0–2 days'
                            WHEN o.delivery_days <= 5 THEN '3–5 days'
                            WHEN o.delivery_days <= 10 THEN '6–10 days'
                            WHEN o.delivery_days <= 15 THEN '11–15 days'
                            ELSE '16+ days'
                        END AS delivery_range,
                        COUNT(DISTINCT o.order_id) AS orders
                    {chart_joins}
                    WHERE {where_clause}
                    GROUP BY
                        CASE
                            WHEN o.delivery_days IS NULL THEN 'Not delivered / unavailable'
                            WHEN o.delivery_days <= 2 THEN '0–2 days'
                            WHEN o.delivery_days <= 5 THEN '3–5 days'
                            WHEN o.delivery_days <= 10 THEN '6–10 days'
                            WHEN o.delivery_days <= 15 THEN '11–15 days'
                            ELSE '16+ days'
                        END
                    ORDER BY MIN(COALESCE(o.delivery_days, 999999))
                """), conn, params=query_params
            )

            seller_delivery_chart_df = pd.read_sql(
                text(f"""
                    SELECT
                        oi.seller_id,
                        COALESCE(s.seller_city, 'Unknown') AS seller_city,
                        COALESCE(s.seller_state, 'Unknown') AS seller_state,
                        COUNT(DISTINCT CASE WHEN LOWER(COALESCE(o.delivery_status, '')) = 'early' THEN o.order_id END) AS early_orders,
                        COUNT(DISTINCT CASE WHEN LOWER(COALESCE(o.delivery_status, '')) IN ('on time', 'on_time') THEN o.order_id END) AS ontime_orders,
                        COUNT(DISTINCT CASE WHEN LOWER(COALESCE(o.delivery_status, '')) = 'late' THEN o.order_id END) AS late_orders
                    {chart_joins}
                    WHERE {where_clause}
                      AND oi.seller_id IS NOT NULL
                    GROUP BY oi.seller_id, s.seller_city, s.seller_state
                    ORDER BY (early_orders + ontime_orders + late_orders) DESC
                    LIMIT 10
                """), conn, params=query_params
            )

            payment_chart_df = pd.read_sql(
                text(f"""
                    SELECT COALESCE(pay_chart.payment_type, 'Unknown') AS payment_type,
                           COUNT(DISTINCT o.order_id) AS orders
                    FROM olist_orders_dataset o
                    LEFT JOIN olist_customers_dataset c ON o.customer_id = c.customer_id
                    LEFT JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
                    LEFT JOIN olist_products_dataset p ON oi.product_id = p.product_id
                    LEFT JOIN product_category_name_translation t ON p.product_category_name = t.product_category_name
                    LEFT JOIN olist_sellers_dataset s ON oi.seller_id = s.seller_id
                    LEFT JOIN (
                        SELECT order_id, payment_type
                        FROM olist_order_payments_dataset
                    ) pay_chart ON o.order_id = pay_chart.order_id
                    LEFT JOIN (
                        SELECT order_id, ROUND(AVG(review_score), 2) AS average_review,
                               GROUP_CONCAT(DISTINCT review_score) AS review_scores
                        FROM olist_order_reviews_dataset GROUP BY order_id
                    ) rev ON o.order_id = rev.order_id
                    WHERE {where_clause}
                    GROUP BY COALESCE(pay_chart.payment_type, 'Unknown')
                    ORDER BY orders DESC
                """), conn, params=query_params
            )

        st.markdown("#### Order Status Distribution")
        if not order_status_chart_df.empty:
            fig_status = px.pie(
                order_status_chart_df, names="order_status", values="orders",
                hole=0.55, title="Share of orders by status"
            )
            fig_status.update_traces(textposition="inside", textinfo="percent+label")
            st.plotly_chart(fig_status, use_container_width=True, key="monthly_detail_order_status_chart")
        else:
            st.info("No order-status data for this selection.")

        chart_left, chart_right = st.columns(2)
        with chart_left:
            st.markdown("#### Revenue by Product Category")
            if not category_chart_df.empty:
                category_chart_df = category_chart_df.sort_values("revenue", ascending=True)
                fig_category = px.bar(
                    category_chart_df, x="revenue", y="category", orientation="h",
                    text="revenue", title="Top 10 categories by revenue",
                    labels={"revenue": "Revenue", "category": "Product Category"}
                )
                fig_category.update_traces(texttemplate="%{text:,.0f}", textposition="outside")
                fig_category.update_layout(yaxis_title=None, xaxis_title="Revenue")
                st.plotly_chart(fig_category, use_container_width=True, key="monthly_detail_category_revenue_chart")
            else:
                st.info("No category revenue data for this selection.")

        # with chart_right:
        #     st.markdown("#### Customer State Distribution")
        #     if not state_chart_df.empty:
        #         state_chart_df = state_chart_df.sort_values("orders", ascending=True)
        #         fig_state = px.bar(
        #             state_chart_df, x="orders", y="customer_state", orientation="h",
        #             text="orders", title="Top 10 states by orders",
        #             labels={"orders": "Orders", "customer_state": "Customer State"}
        #         )
        #         fig_state.update_traces(textposition="outside")
        #         fig_state.update_layout(yaxis_title=None, xaxis_title="Orders")
        #         st.plotly_chart(fig_state, use_container_width=True, key="monthly_detail_state_orders_chart")
        #     else:
        #         st.info("No customer-state data for this selection.")

        # Seller and product insights use distinct chart types and readable labels.
        st.markdown("### Seller and Product Insights")
        chart_left, chart_right = st.columns(2)

        with chart_left:
            st.markdown("#### Top 10 Sellers by Order Volume")
            if not top_sellers_chart_df.empty:
                top_sellers_chart_df["seller_label"] = (
                    top_sellers_chart_df["seller_city"].astype(str)
                    + ", " + top_sellers_chart_df["seller_state"].astype(str)
                    + " · " + top_sellers_chart_df["seller_id"].astype(str).str.slice(0, 8)
                )
                plot_df = top_sellers_chart_df.sort_values("orders", ascending=True)
                fig_seller = px.bar(
                    plot_df, x="orders", y="seller_label", orientation="h",
                    text="orders",
                    hover_data=["seller_id", "seller_city", "seller_state", "order_items"],
                    labels={
                        "orders": "Orders", "seller_label": "Seller location",
                        "seller_id": "Full Seller ID", "order_items": "Order Items",
                        "seller_city": "Seller City", "seller_state": "Seller State"
                    }
                )
                fig_seller.update_traces(textposition="outside")
                fig_seller.update_layout(height=430, yaxis_title=None, xaxis_title="Orders")
                st.plotly_chart(fig_seller, use_container_width=True, key="od_filtered_top_sellers_chart")
            else:
                st.info("No seller records match the selected filters.")

        with chart_right:
            st.markdown("#### Top 10 Products by Order Volume")
            if not top_products_chart_df.empty:
                top_products_chart_df["product_label"] = (
                    top_products_chart_df["category"].astype(str)
                    + " · " + top_products_chart_df["product_id"].astype(str).str.slice(0, 8)
                )
                plot_df = top_products_chart_df.sort_values("orders", ascending=True)
                fig_product = px.bar(
                    plot_df, x="orders", y="product_label", orientation="h",
                    text="orders",
                    hover_data=["product_id", "category", "order_items", "revenue"],
                    labels={
                        "orders": "Orders", "product_label": "Product / Category",
                        "product_id": "Full Product ID", "category": "Product Category",
                        "order_items": "Order Items", "revenue": "Revenue"
                    }
                )
                fig_product.update_traces(textposition="outside")
                fig_product.update_layout(height=430, yaxis_title=None, xaxis_title="Orders")
                st.plotly_chart(fig_product, use_container_width=True, key="od_filtered_top_products_chart")
                st.caption("Product names are not present in the standard Olist products table; category and a shortened ID are shown, with the full ID on hover.")
            else:
                st.info("No product records match the selected filters.")

        chart_left, chart_right = st.columns(2)
        with chart_left:
            st.markdown("#### Top 10 Product Categories by Orders")
            if not top_categories_orders_df.empty:
                plot_df = top_categories_orders_df.sort_values("orders", ascending=True)
                fig_category_orders = px.bar(
                    plot_df, x="orders", y="category", orientation="h",
                    text="orders",
                    hover_data=["order_items"],
                    labels={"orders": "Orders", "category": "Product Category", "order_items": "Order Items"}
                )
                fig_category_orders.update_traces(textposition="outside")
                fig_category_orders.update_layout(height=430, yaxis_title=None, xaxis_title="Orders")
                st.plotly_chart(fig_category_orders, use_container_width=True, key="od_filtered_category_orders_chart")
            else:
                st.info("No product-category records match the selected filters.")

        with chart_right:
            st.markdown("#### Delivery Days Distribution")
            if not delivery_days_chart_df.empty:
                fig_days = px.bar(
                    delivery_days_chart_df, x="delivery_range", y="orders",
                    text="orders",
                    labels={"delivery_range": "Delivery Time", "orders": "Orders"}
                )
                fig_days.update_traces(textposition="outside")
                fig_days.update_layout(height=430, xaxis_title=None, yaxis_title="Orders")
                st.plotly_chart(fig_days, use_container_width=True, key="od_filtered_delivery_days_chart")
            else:
                st.info("No delivery-day data matches the selected filters.")

        st.markdown("#### Seller Delivery Performance")
        if not seller_delivery_chart_df.empty:
            seller_delivery_chart_df["seller_label"] = (
                seller_delivery_chart_df["seller_city"].astype(str)
                + ", " + seller_delivery_chart_df["seller_state"].astype(str)
                + " · " + seller_delivery_chart_df["seller_id"].astype(str).str.slice(0, 8)
            )
            seller_delivery_plot = seller_delivery_chart_df.melt(
                id_vars=["seller_label", "seller_id", "seller_city", "seller_state"],
                value_vars=["early_orders", "ontime_orders", "late_orders"],
                var_name="delivery_group", value_name="orders"
            )
            seller_delivery_plot["delivery_group"] = seller_delivery_plot["delivery_group"].map({
                "early_orders": "Early", "ontime_orders": "On Time", "late_orders": "Late"
            })
            fig_seller_delivery = px.bar(
                seller_delivery_plot,
                x="seller_label", y="orders", color="delivery_group",
                barmode="group", hover_data=["seller_id", "seller_city", "seller_state"],
                labels={
                    "seller_label": "Seller", "orders": "Orders",
                    "delivery_group": "Delivery Status", "seller_id": "Full Seller ID"
                }
            )
            fig_seller_delivery.update_layout(height=450, xaxis_title=None, yaxis_title="Orders")
            st.plotly_chart(fig_seller_delivery, use_container_width=True, key="od_filtered_seller_delivery_chart")
        else:
            st.info("No seller delivery-performance records match the selected filters.")

        chart_left, chart_right = st.columns(2)
        with chart_left:
            st.markdown("#### Payment Method Distribution")
            if not payment_chart_df.empty:
                fig_payment = px.treemap(
                    payment_chart_df, path=["payment_type"], values="orders",
                    title="Orders by payment method"
                )
                st.plotly_chart(fig_payment, use_container_width=True, key="monthly_detail_payment_treemap")
            else:
                st.info("No payment-method data for this selection.")

        with chart_right:
            st.markdown("#### Delivery Performance")
            if not delivery_chart_df.empty:
                fig_delivery = px.bar(
                    delivery_chart_df, x="delivery_status", y="orders",
                    text="orders", title="Orders by delivery performance",
                    labels={"delivery_status": "Delivery Status", "orders": "Orders"}
                )
                fig_delivery.update_traces(textposition="outside")
                fig_delivery.update_layout(xaxis_title=None, yaxis_title="Orders")
                st.plotly_chart(fig_delivery, use_container_width=True, key="monthly_detail_delivery_chart")
            else:
                st.info("No delivery-performance data for this selection.")

    if detail_df.empty:
        st.info("No individual order records match the selected drill-down and applied filters.")
        return

    if max_rows is None:
        st.caption(f"Showing all {len(detail_df):,} matching order-item rows. KPIs above use the complete filtered result.")
    else:
        st.caption(f"Showing {len(detail_df):,} order-item rows (maximum {max_rows:,} displayed) from {total_order_items:,} matching order items. KPIs above use the complete filtered result.")
    st.dataframe(detail_df, use_container_width=True, hide_index=True, height=420)
    st.download_button(
        "⬇️ Download displayed records (CSV)",
        data=detail_df.to_csv(index=False).encode("utf-8-sig"),
        file_name="cart2insights_selected_order_details.csv",
        mime="text/csv",
        key="download_" + str(abs(hash(tuple(sorted((str(k), str(v)) for k, v in filters.items())))))
    )

def get_date_bounds(date_range):
    """
    Normalize Streamlit date_input output.

    - Two selected dates: use them as start and end.
    - One selected date: use that date for both start and end.
    - No selected date: return (None, None).
    """
    if isinstance(date_range, (tuple, list)):
        if len(date_range) == 0:
            return None, None
        if len(date_range) == 1:
            return date_range[0], date_range[0]
        return date_range[0], date_range[1]

    # Streamlit returns a single date when the user selects only one date.
    return date_range, date_range


# ====================================================
# PAGE CONFIG
# ====================================================

st.set_page_config(
    page_title="Cart2Insights",
    page_icon="📊",
    layout="wide"
)

# ====================================================
# DATABASE CONNECTION
# ====================================================

@st.cache_resource
def get_engine():

    username = "root"
    password = quote_plus("Guvi@2026")

    engine = create_engine(
        f"mysql+pymysql://{username}:{password}@localhost:3306/cart2insights"
    )

    return engine


engine = get_engine()

def navigate_from_home(target_page):
    """Select an existing dashboard page when a Home card is clicked."""
    st.session_state["navigation"] = target_page


# ====================================================
# SIDEBAR
# ====================================================

with st.sidebar:

    st.markdown("# 🛒 Cart2Insights")

    st.divider()

    page = st.radio(
        "Navigation",
        [
            "🏠 Home",
            "📊 Executive Overview",
            "👥 Customer Analytics",
            "🚚 Order & Delivery Analytics",
            "🛍️ Product & Seller Analytics",
            "💳 Payment & Review Analytics",
            "💡 Business Insights & Recommendations"
        ],
        key="navigation"
    )

    # One shared date filter for every analytics module.
    # Initialize it once; page navigation and reruns do not overwrite it.
    if "global_date_range" not in st.session_state:
        st.session_state["global_date_range"] = (
            date(2017, 1, 1),
            date(2018, 12, 31)
        )

    st.divider()
    st.markdown("### 📅 Global Date Filter")
    global_date_range = st.date_input(
        "Select date range",
        key="global_date_range",
        help="This date selection is shared by the five existing analytics modules. Business Insights uses independent year filters."
    )

# Normalize the shared widget value once for use by every page.
start_date, end_date = get_date_bounds(global_date_range)

# ====================================================
# HOME SCREEN
# ====================================================

if page == "🏠 Home":

    # Home-page styling only; the analytics pages and their flow remain unchanged.
    st.markdown(
        """
        <style>
        .home-hero {
            padding: 38px 42px;
            border-radius: 18px;
            background: linear-gradient(120deg, #142b4a 0%, #1d5273 58%, #287b83 100%);
            color: white;
            margin: 8px 0 28px 0;
        }
        .home-eyebrow {
            color: #c7e7ee;
            font-size: 0.82rem;
            font-weight: 700;
            letter-spacing: 2px;
            text-transform: uppercase;
            margin-bottom: 12px;
        }
        .home-title {
            color: white;
            font-size: 2.55rem;
            font-weight: 750;
            line-height: 1.15;
            margin: 0 0 12px 0;
        }
        .home-subtitle {
            color: #e2edf4;
            font-size: 1.08rem;
            line-height: 1.6;
            max-width: 780px;
            margin: 0;
        }
        .home-section-title {
            font-size: 1.35rem;
            font-weight: 700;
            color: inherit;
            margin: 10px 0 6px 0;
        }
        .home-section-copy {
            color: #64748b;
            margin-bottom: 18px;
        }
        /* Home navigation cards */
        div[data-testid="stButton"] > button {
            width: 100%;
            min-height: 190px;
            height: 190px;
            display: flex;
            align-items: flex-start;
            justify-content: flex-start;
            text-align: left;
            white-space: pre-wrap;
            border: 1px solid rgba(128, 145, 165, 0.32);
            border-radius: 14px;
            padding: 20px;
            background: rgba(128, 145, 165, 0.045);
            transition: border-color 0.18s ease, background 0.18s ease,
                        transform 0.18s ease, box-shadow 0.18s ease;
        }
        div[data-testid="stButton"] > button:hover {
            border-color: #287b83;
            background: rgba(40, 123, 131, 0.09);
            transform: translateY(-3px);
            box-shadow: 0 7px 18px rgba(20, 43, 74, 0.09);
        }
        div[data-testid="stButton"] > button:focus {
            border-color: #287b83;
            box-shadow: 0 0 0 2px rgba(40, 123, 131, 0.2);
        }
        div[data-testid="stButton"] > button p {
            text-align: left;
            line-height: 1.55;
            white-space: pre-wrap;
        }
        .home-card-icon {
            font-size: 1.65rem;
            margin-bottom: 9px;
        }
        .home-card-title {
            font-size: 1.02rem;
            font-weight: 700;
            margin-bottom: 7px;
        }
        .home-card-copy {
            font-size: 0.91rem;
            line-height: 1.5;
            color: #718096;
        }
        .home-footer {
            border-top: 1px solid rgba(128, 145, 165, 0.28);
            margin-top: 26px;
            padding-top: 16px;
            color: #718096;
            font-size: 0.85rem;
        }
        </style>

        <section class="home-hero">
           <!-- <div class="home-eyebrow">E-commerce business intelligence</div> -->
            <div class="home-title">🛒 Cart2Insights</div>
            <p class="home-subtitle">
                Turn e-commerce data into clear business decisions.
                Explore sales performance, understand customer behaviour,
                monitor delivery operations, and evaluate products,
                sellers, payments, and customer feedback.
            </p>
        </section>
        """,
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="home-section-title">Explore your business performance</div>'
        '<div class="home-section-copy">Choose an analytics area from the navigation panel to investigate the metrics that matter.</div>',
        unsafe_allow_html=True
    )

    # Each card selects its matching page in the existing sidebar navigation.
    home_cards = [
        ("📊", "Executive Overview",
         "Get a high-level view of revenue, orders, customers, sellers, reviews, and average order value.",
         "📊 Executive Overview"),
        ("👥", "Customer Analytics",
         "Understand customer distribution and identify the states and cities with the strongest customer presence.",
         "👥 Customer Analytics"),
        ("🚚", "Order & Delivery",
         "Track order status, delivery performance, delays, cancellations, and monthly order trends.",
         "🚚 Order & Delivery Analytics"),
        ("🛍️", "Product & Seller",
         "Compare product categories, top-selling products, seller revenue, and seller order performance.",
         "🛍️ Product & Seller Analytics"),
        ("💳", "Payment & Reviews",
         "Explore payment preferences, installment usage, review scores, and feedback by payment method.",
         "💳 Payment & Review Analytics"),
        ("💡", "Business Insights & Recommendations",
         "Compare years, assess sales risks and seller performance, and identify actionable business opportunities.",
         "💡 Business Insights & Recommendations")
    ]

    card_columns = st.columns(3)

    for index, (icon, title, description, target_page) in enumerate(home_cards):
        with card_columns[index % 3]:
            st.button(
                f"{icon}  **{title}**  \n{description}  \n↗ Open analytics",
                key=f"home_navigation_card_{index}",
                use_container_width=True,
                on_click=navigate_from_home,
                args=(target_page,)
            )

    st.markdown("<br>", unsafe_allow_html=True)

    st.markdown(
        '<div class="home-section-title">Built for practical decision-making</div>'
        '<div class="home-section-copy">The dashboard brings data analysis and business context together in one place.</div>',
        unsafe_allow_html=True
    )

    value_col1, value_col2, value_col3 = st.columns(3)

    with value_col1:
        st.markdown("**🎯 Identify opportunities**")
        st.caption("Spot customer, product, and seller segments that deserve attention.")

    with value_col2:
        st.markdown("**⚙️ Monitor operations**")
        st.caption("Review delivery timelines, order outcomes, and cancellation patterns.")

    with value_col3:
        st.markdown("**💡 Make informed decisions**")
        st.caption("Use the selected-period metrics and charts to guide business actions.")

    st.markdown(
        """
        <div class="home-footer">
            Cart2Insights
        </div>
        """,
        unsafe_allow_html=True
    )


# ====================================================
# EXECUTIVE OVERVIEW
# ====================================================

if page == "📊 Executive Overview":

    # ------------------------------------------------
    # Header
    # ------------------------------------------------

    st.title("📊 Executive Overview")
    st.caption(f"Showing data from {start_date} to {end_date}" if start_date and end_date else "Select a date or date range in the sidebar.")
    st.divider()

    # ------------------------------------------------
    # KPIs
    # ------------------------------------------------

    with engine.connect() as conn:

        revenue = conn.execute(
            text("""
                SELECT ROUND(SUM(oi.total_amount),2)

                FROM olist_order_items_dataset oi

                INNER JOIN olist_orders_dataset o
                    ON oi.order_id = o.order_id

                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """),
            {
                "start_date": start_date,
                "end_date": end_date
            }
        ).scalar() or 0

        orders = conn.execute(
            text("""
                SELECT COUNT(DISTINCT order_id)

                FROM olist_orders_dataset

                WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """),
            {
                "start_date": start_date,
                "end_date": end_date
            }
        ).scalar() or 0

        customers = conn.execute(
            text("""
                SELECT COUNT(DISTINCT c.customer_unique_id)
                FROM olist_customers_dataset c
                INNER JOIN olist_orders_dataset o
                    ON c.customer_id = o.customer_id
                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """),
            {
                "start_date": start_date,
                "end_date": end_date
            }
        ).scalar() or 0

        sellers = conn.execute(
            text("""
                SELECT COUNT(DISTINCT oi.seller_id)

                FROM olist_order_items_dataset oi

                INNER JOIN olist_orders_dataset o
                    ON oi.order_id = o.order_id

                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """),
            {
                "start_date": start_date,
                "end_date": end_date
            }
        ).scalar() or 0

        reviews = conn.execute(
            text("""
                SELECT ROUND(
                    AVG(r.review_score),2
                )

                FROM olist_order_reviews_dataset r

                INNER JOIN olist_orders_dataset o
                    ON r.order_id = o.order_id

                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """),
            {
                "start_date": start_date,
                "end_date": end_date
            }
        ).scalar()

        aov = conn.execute(
            text("""
                SELECT ROUND(
                    AVG(order_total),2
                )

                FROM
                (
                    SELECT
                        oi.order_id,
                        SUM(oi.total_amount) AS order_total

                    FROM olist_order_items_dataset oi

                    INNER JOIN olist_orders_dataset o
                        ON oi.order_id = o.order_id

                    WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)

                    GROUP BY oi.order_id

                ) x
            """),
            {
                "start_date": start_date,
                "end_date": end_date
            }
        ).scalar() or 0
        

    # ------------------------------------------------
    # KPI ROW 1
    # ------------------------------------------------

    k1, k2, k3 = st.columns(3)

    with k1:

        st.metric(
            "💰 Revenue",
            f"₹ {revenue:,.0f}"
        )

    with k2:

        st.metric(
            "📦 Orders",
            f"{orders:,}"
        )

    with k3:

        st.metric(
            "👥 Customers",
            f"{customers:,}"
        )

    # ------------------------------------------------
    # KPI ROW 2
    # ------------------------------------------------

    k4, k5, k6 = st.columns(3)

    with k4:

        st.metric(
            "🏪 Sellers",
            f"{sellers:,}"
        )

    with k5:

        st.metric(
            "⭐ Avg Review",
            f"{reviews:.2f}" if reviews is not None else "N/A"
        )

    with k6:

        st.metric(
            "💳 Avg Order Value",
            f"₹ {aov:,.0f}"
        )

    st.divider()

    # ------------------------------------------------
    # EXECUTIVE REVENUE TREND
    # ------------------------------------------------

    st.divider()
    st.subheader("📈 Monthly Revenue Performance")

    with engine.connect() as conn:
        executive_monthly_df = pd.read_sql(
            text("""
                SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS month,
                       COUNT(DISTINCT o.order_id) AS orders,
                       ROUND(SUM(oi.total_amount), 2) AS revenue
                FROM olist_orders_dataset o
                INNER JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                GROUP BY DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m')
                ORDER BY month
            """),
            conn,
            params={"start_date": start_date, "end_date": end_date}
        )

    if not executive_monthly_df.empty:
        executive_trend_fig = px.line(
            executive_monthly_df,
            x="month",
            y="revenue",
            markers=True,
            custom_data=["orders"],
            labels={"month": "Month", "revenue": "Revenue (₹)"}
        )
        executive_trend_fig.update_layout(
            height=390,
            xaxis_title="Month",
            yaxis_title="Revenue (₹)"
        )
        executive_trend_fig.update_traces(
            hovertemplate="Month: %{x}<br>Revenue: ₹%{y:,.2f}<br>Orders: %{customdata[0]:,}<br><extra></extra>"
        )
        st.plotly_chart(
            executive_trend_fig,
            use_container_width=True,
            key="executive_monthly_revenue_trend"
        )
    else:
        st.info("No monthly revenue data is available for the selected global date range.")

    # ------------------------------------------------
    # EXECUTIVE BUSINESS PERFORMANCE CHARTS
    # Every chart uses the same global start_date/end_date.
    # Queries are separated to prevent join multiplication
    # from inflating revenue or order counts.
    # ------------------------------------------------

    st.divider()
    st.subheader("📊 Business Performance Insights")
    st.caption("All charts below reflect the Global Date Filter selected in the sidebar.")

    with engine.connect() as conn:
        top_categories_df = pd.read_sql(
            text("""
                SELECT
                    COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') AS category,
                    ROUND(SUM(oi.price), 2) AS revenue
                FROM olist_orders_dataset o
                INNER JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
                LEFT JOIN olist_products_dataset p ON oi.product_id = p.product_id
                LEFT JOIN product_category_name_translation t
                    ON p.product_category_name = t.product_category_name
                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                GROUP BY COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown')
                ORDER BY revenue DESC
                LIMIT 10
            """),
            conn,
            params={"start_date": start_date, "end_date": end_date}
        )

        top_cities_df = pd.read_sql(
            text("""
                SELECT
                    COALESCE(c.customer_city, 'Unknown') AS city,
                    COUNT(DISTINCT o.order_id) AS orders
                FROM olist_orders_dataset o
                INNER JOIN olist_customers_dataset c ON o.customer_id = c.customer_id
                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                GROUP BY COALESCE(c.customer_city, 'Unknown')
                ORDER BY orders DESC
                LIMIT 10
            """),
            conn,
            params={"start_date": start_date, "end_date": end_date}
        )

        top_products_df = pd.read_sql(
            text("""
                SELECT
                    oi.product_id,
                    ROUND(SUM(oi.price), 2) AS revenue,
                    COUNT(*) AS items_sold
                FROM olist_orders_dataset o
                INNER JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                GROUP BY oi.product_id
                ORDER BY revenue DESC
                LIMIT 10
            """),
            conn,
            params={"start_date": start_date, "end_date": end_date}
        )

        payment_preferences_df = pd.read_sql(
            text("""
                SELECT
                    COALESCE(pay.payment_type, 'Unknown') AS payment_type,
                    COUNT(*) AS payment_records,
                    ROUND(SUM(pay.payment_value), 2) AS payment_value
                FROM olist_orders_dataset o
                INNER JOIN olist_order_payments_dataset pay ON o.order_id = pay.order_id
                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                GROUP BY COALESCE(pay.payment_type, 'Unknown')
                ORDER BY payment_records DESC
            """),
            conn,
            params={"start_date": start_date, "end_date": end_date}
        )

        order_status_df = pd.read_sql(
            text("""
                SELECT COALESCE(order_status, 'Unknown') AS order_status,
                       COUNT(*) AS orders
                FROM olist_orders_dataset
                WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                GROUP BY COALESCE(order_status, 'Unknown')
                ORDER BY orders DESC
            """),
            conn,
            params={"start_date": start_date, "end_date": end_date}
        )

        delivery_performance_df = pd.read_sql(
            text("""
                SELECT COALESCE(delivery_status, 'Unknown') AS delivery_status,
                       COUNT(*) AS orders
                FROM olist_orders_dataset
                WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                GROUP BY COALESCE(delivery_status, 'Unknown')
                ORDER BY orders DESC
            """),
            conn,
            params={"start_date": start_date, "end_date": end_date}
        )

    # Top categories and top cities
    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.markdown("#### 🏷️ Top 10 Product Categories by Revenue")
        if not top_categories_df.empty:
            plot_df = top_categories_df.sort_values("revenue", ascending=True)
            fig = px.bar(
                plot_df, x="revenue", y="category", orientation="h",
                text="revenue",
                labels={"revenue": "Revenue (₹)", "category": "Product Category"}
            )
            fig.update_traces(texttemplate="₹%{text:,.0f}", textposition="outside")
            fig.update_layout(height=420, yaxis_title=None, xaxis_title="Revenue (₹)")
            st.plotly_chart(fig, use_container_width=True, key="executive_top_categories_chart")
        else:
            st.info("No product-category revenue data for this date range.")

    with chart_right:
        st.markdown("#### 🏙️ Top 10 Cities by Orders")
        if not top_cities_df.empty:
            plot_df = top_cities_df.sort_values("orders", ascending=True)
            fig = px.bar(
                plot_df, x="orders", y="city", orientation="h",
                text="orders",
                labels={"orders": "Orders", "city": "Customer City"}
            )
            fig.update_traces(textposition="outside")
            fig.update_layout(height=420, yaxis_title=None, xaxis_title="Orders")
            st.plotly_chart(fig, use_container_width=True, key="executive_top_cities_chart")
        else:
            st.info("No city-level order data for this date range.")

    # Top products and payment preferences
    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.markdown("#### 🛍️ Top 10 Products by Revenue")
        if not top_products_df.empty:
            top_products_df["product_label"] = (
                top_products_df["product_id"].astype(str).str.slice(0, 12) + "…"
            )
            plot_df = top_products_df.sort_values("revenue", ascending=True)
            fig = px.bar(
                plot_df, x="revenue", y="product_label", orientation="h",
                text="revenue", hover_data=["product_id", "items_sold"],
                labels={
                    "revenue": "Revenue (₹)",
                    "product_label": "Product ID (short)",
                    "product_id": "Full Product ID",
                    "items_sold": "Items Sold"
                }
            )
            fig.update_traces(texttemplate="₹%{text:,.0f}", textposition="outside")
            fig.update_layout(height=420, yaxis_title=None, xaxis_title="Revenue (₹)")
            st.plotly_chart(fig, use_container_width=True, key="executive_top_products_revenue_chart")
            st.caption("Olist does not provide product names in the products table; product IDs are shown instead.")
        else:
            st.info("No product revenue data for this date range.")

    with chart_right:
        st.markdown("#### 💳 Payment Preferences")
        if not payment_preferences_df.empty:
            fig = px.pie(
                payment_preferences_df,
                names="payment_type",
                values="payment_records",
                hover_data=["payment_value"],
                hole=0.48
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            fig.update_layout(height=420, legend_title_text="Payment Method")
            st.plotly_chart(fig, use_container_width=True, key="executive_payment_preferences_chart")
            st.caption("Distribution is based on payment records; hover to inspect payment value.")
        else:
            st.info("No payment data for this date range.")

    # Order and delivery performance
    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.markdown("#### 📦 Order Status Distribution")
        if not order_status_df.empty:
            fig = px.pie(
                order_status_df,
                names="order_status",
                values="orders",
                hole=0.48
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            fig.update_layout(height=390, legend_title_text="Order Status")
            st.plotly_chart(fig, use_container_width=True, key="executive_order_status_chart")
        else:
            st.info("No order-status data for this date range.")

    with chart_right:
        st.markdown("#### 🚚 Delivery Performance")
        if not delivery_performance_df.empty:
            plot_df = delivery_performance_df.sort_values("orders", ascending=True)
            fig = px.bar(
                plot_df, x="orders", y="delivery_status", orientation="h",
                text="orders",
                labels={"orders": "Orders", "delivery_status": "Delivery Status"}
            )
            fig.update_traces(textposition="outside")
            fig.update_layout(height=390, yaxis_title=None, xaxis_title="Orders")
            st.plotly_chart(fig, use_container_width=True, key="executive_delivery_performance_chart")
        else:
            st.info("No delivery-performance data for this date range.")

    # ------------------------------------------------
    # FULL-WIDTH DETAILED RECORDS
    # Automatically uses the global date range; no second date selector.
    # The Executive Overview table loads all matching order-item rows.
    # ------------------------------------------------

    st.divider()
    st.caption("All records below are filtered automatically using the Global Date Filter. Use CSV export to save the complete displayed result.")

    render_order_level_details(
        {},
        start_date,
        end_date,
        "Detailed Order Records",
        max_rows=None
    )

    st.success(
        """
✅ Database Connected Successfully

✅ Executive Metrics Loaded

✅ Dashboard Working
        """
    )
    
# ====================================================
# CUSTOMER ANALYTICS
# ====================================================

if page == "👥 Customer Analytics":

    st.title("👥 Customer Analytics")
    st.caption(f"Showing data from {start_date} to {end_date}" if start_date and end_date else "Select a date or date range in the sidebar.")

    st.divider()

    # ==============================================
    # CUSTOMER DATA
    # ==============================================

    with engine.connect() as conn:

        total_customers = conn.execute(
            text("""
                SELECT COUNT(DISTINCT c.customer_unique_id)
                FROM olist_customers_dataset c
                INNER JOIN olist_orders_dataset o
                    ON c.customer_id = o.customer_id
                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """),
            {
                "start_date": start_date,
                "end_date": end_date
            }
        ).scalar() or 0

        total_customer_orders = conn.execute(
            text("""
                SELECT COUNT(DISTINCT order_id)
                FROM olist_orders_dataset
                WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """),
            {"start_date": start_date, "end_date": end_date}
        ).scalar() or 0

        top_state_df = pd.read_sql(
            text("""
                SELECT
                    c.customer_state,
                    COUNT(DISTINCT c.customer_unique_id) AS customer_count,
                    COUNT(DISTINCT o.order_id) AS order_count

                FROM olist_customers_dataset c

                INNER JOIN olist_orders_dataset o
                    ON c.customer_id = o.customer_id

                WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)

                GROUP BY c.customer_state

                ORDER BY customer_count DESC

                LIMIT 10
            """),
            conn,
            params={
                "start_date": start_date,
                "end_date": end_date
            }
        )
        
        top_city_df = pd.read_sql(
                text("""
                    SELECT
                        c.customer_city,
                        COUNT(DISTINCT c.customer_unique_id) AS customer_city_count,
                        COUNT(DISTINCT o.order_id) AS order_count
    
                    FROM olist_customers_dataset c
    
                    INNER JOIN olist_orders_dataset o
                        ON c.customer_id = o.customer_id
    
                    WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
    
                    GROUP BY c.customer_city
    
                    ORDER BY customer_city_count DESC
    
                    LIMIT 10
                """),
                conn,
                params={
                    "start_date": start_date,
                    "end_date": end_date
                }
            )    

    # ==============================================
    # KPI ROW
    # ==============================================

    top_state = (
        top_state_df.iloc[0]["customer_state"]
        if not top_state_df.empty else "N/A"
    )

    top_city = (
        top_city_df.iloc[0]["customer_city"]
        if not top_city_df.empty else "N/A"
    )

    

    k1, k2 , k3 = st.columns(3)

    with k1:

        st.metric(
            "👥 Total Customers",
            f"{total_customers:,}"
        )

    with k2:

        st.metric(
            "🌍 Top Customer State",
            top_state
        )

    with k3:

        st.metric(
            "📦 Total Orders",
            f"{total_customer_orders:,}"
        )

    st.divider()

    # ==============================================
    # BAR CHART
    # ==============================================

    st.subheader("Top 10 Customer States")

    if not top_state_df.empty:
        customer_state_fig = px.bar(
            top_state_df.sort_values("customer_count", ascending=True),
            x="customer_count", y="customer_state", orientation="h",
            color="customer_count", text="customer_count",
            custom_data=["customer_state", "order_count"],
            color_continuous_scale="Blues",
            labels={"customer_count": "Unique Customers", "customer_state": "Customer State"}
        )
        customer_state_fig.update_layout(
            height=480, showlegend=False, coloraxis_showscale=False,
            xaxis_title="Unique Customers", yaxis_title="Customer State"
        )
        customer_state_fig.update_traces(textposition="outside")
        state_event = st.plotly_chart(
            customer_state_fig, use_container_width=True,
            key="customer_state_select", on_select="rerun", selection_mode="points"
        )
        selected_state = get_selected_plotly_value(state_event, "y")
    else:
        selected_state = None
        st.info("No customer state data available for the selected date range.")

    st.caption("Customer counts use distinct customer_unique_id values. Orders are counted separately.")

    if selected_state:
        st.divider()
        st.subheader(f"📍 Customer Drill-down: {selected_state}")
        with engine.connect() as conn:
            state_summary = conn.execute(
                text("""
                    SELECT COUNT(DISTINCT c.customer_unique_id) AS unique_customers,
                           COUNT(DISTINCT o.order_id) AS total_orders
                    FROM olist_customers_dataset c
                    INNER JOIN olist_orders_dataset o ON c.customer_id = o.customer_id
                    WHERE c.customer_state = :selected_state
                      AND o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                """),
                {"selected_state": selected_state, "start_date": start_date, "end_date": end_date}
            ).mappings().first()

            state_cities_df = pd.read_sql(
                text("""
                    SELECT c.customer_city,
                           COUNT(DISTINCT c.customer_unique_id) AS unique_customers,
                           COUNT(DISTINCT o.order_id) AS total_orders
                    FROM olist_customers_dataset c
                    INNER JOIN olist_orders_dataset o ON c.customer_id = o.customer_id
                    WHERE c.customer_state = :selected_state
                      AND o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY c.customer_city
                    ORDER BY unique_customers DESC LIMIT 10
                """), conn,
                params={"selected_state": selected_state, "start_date": start_date, "end_date": end_date}
            )
            state_categories_df = pd.read_sql(
                text("""
                    SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') AS category,
                           COUNT(*) AS items_sold,
                           ROUND(SUM(oi.total_amount), 2) AS revenue
                    FROM olist_customers_dataset c
                    INNER JOIN olist_orders_dataset o ON c.customer_id = o.customer_id
                    INNER JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
                    INNER JOIN olist_products_dataset p ON oi.product_id = p.product_id
                        LEFT JOIN product_category_name_translation t ON p.product_category_name = t.product_category_name
                    WHERE c.customer_state = :selected_state AND o.order_status = 'delivered'
                      AND o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown')
                    ORDER BY items_sold DESC LIMIT 10
                """), conn,
                params={"selected_state": selected_state, "start_date": start_date, "end_date": end_date}
            )
            state_payments_df = pd.read_sql(
                text("""
                    SELECT p.payment_type,
                           COUNT(DISTINCT p.order_id) AS orders,
                           ROUND(SUM(p.payment_value), 2) AS payment_value
                    FROM olist_customers_dataset c
                    INNER JOIN olist_orders_dataset o ON c.customer_id = o.customer_id
                    INNER JOIN olist_order_payments_dataset p ON o.order_id = p.order_id
                    WHERE c.customer_state = :selected_state
                      AND o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY p.payment_type ORDER BY orders DESC
                """), conn,
                params={"selected_state": selected_state, "start_date": start_date, "end_date": end_date}
            )

        m1, m2 = st.columns(2)
        m1.metric("Unique Customers", f"{int(state_summary['unique_customers'] or 0):,}")
        m2.metric("Orders", f"{int(state_summary['total_orders'] or 0):,}")
        st.markdown("**Top Cities by Unique Customers**")
        if not state_cities_df.empty:
            city_fig = px.bar(
                state_cities_df.sort_values("unique_customers", ascending=True),
                x="unique_customers", y="customer_city", orientation="h",
                color="unique_customers", text="unique_customers",
                color_continuous_scale="Teal",
                labels={"unique_customers": "Unique Customers", "customer_city": "City"}
            )
            city_fig.update_layout(height=380, showlegend=False, coloraxis_showscale=False)
            city_fig.update_traces(textposition="outside")
            # Static chart: selecting a city does not open a city drill-down.
            st.plotly_chart(city_fig, use_container_width=True, key="customer_city_static")

        # Collect selections across the state-level tables. Values selected
        # within a table use OR; selections across tables use AND.
        customer_combined_filters = {"customer_state": [selected_state]}
        left, right = st.columns(2)
        with left:
            st.markdown("**Top Cities by Unique Customers**")
            selected_city_rows = show_multi_select_dataframe(state_cities_df, "customer_state_city_rows")
            if selected_city_rows:
                customer_combined_filters["customer_city"] = sorted({
                    str(row["customer_city"]) for row in selected_city_rows if row.get("customer_city") is not None
                })
            st.markdown("**Most Purchased Product Categories**")
            selected_category_rows = show_multi_select_dataframe(state_categories_df, "customer_state_category_rows")
            if selected_category_rows:
                customer_combined_filters["category"] = sorted({
                    str(row["category"]) for row in selected_category_rows if row.get("category") is not None
                })
        with right:
            st.markdown("**Payment Preferences by Orders**")
            if not state_payments_df.empty:
                payment_state_fig = px.bar(
                    state_payments_df, x="payment_type", y="orders", text="orders",
                    color="orders", color_continuous_scale="Teal"
                )
                payment_state_fig.update_layout(height=330, showlegend=False, coloraxis_showscale=False)
                payment_state_fig.update_traces(textposition="outside")
                st.plotly_chart(payment_state_fig, use_container_width=True)
                selected_payment_rows = show_multi_select_dataframe(state_payments_df, "customer_state_payment_rows")
                if selected_payment_rows:
                    customer_combined_filters["payment_type"] = sorted({
                        str(row["payment_type"]) for row in selected_payment_rows if row.get("payment_type") is not None
                    })
            else:
                st.info("No payment data available for this state.")

        # One combined result action for all selected Customer Analytics tables.
        active_customer_filters = {
            key: value for key, value in customer_combined_filters.items()
            if value
        }
        st.divider()
        if any(key != "customer_state" for key in active_customer_filters):
            st.caption(
                "Selections from the tables are combined: multiple choices in one field "
                "are included together, while different fields narrow the result."
            )
            if st.button("🔎 View Combined Results", key="customer_view_combined_results", type="primary"):
                st.session_state["customer_combined_result_filters"] = active_customer_filters
        current_customer_result_scope = f"{start_date}_{end_date}_{selected_state}"
        if st.session_state.get("customer_combined_result_scope") != current_customer_result_scope:
            st.session_state.pop("customer_combined_result_filters", None)
            st.session_state["customer_combined_result_scope"] = current_customer_result_scope
        if st.session_state.get("customer_combined_result_filters"):
            if st.button("✖ Clear Combined Results", key="customer_clear_combined_results"):
                st.session_state.pop("customer_combined_result_filters", None)
                st.rerun()
            render_order_level_details(
                st.session_state["customer_combined_result_filters"],
                start_date, end_date,
                "Combined Customer, Product & Payment Results"
            )

        st.markdown("**Business Opportunities**")
        if not state_payments_df.empty:
            method = str(state_payments_df.iloc[0]["payment_type"]).replace("_", " ").title()
            st.info(f"{method} is the leading payment method by order count in {selected_state}. Test a targeted offer and measure conversion and average order value before scaling.")
        if not state_categories_df.empty:
            category = str(state_categories_df.iloc[0]["category"])
            st.info(f"{category} is the leading delivered category by item volume in {selected_state}. Review inventory and test a location-specific campaign.")

    st.info(
        f"There are **{total_customers:,} unique customers** and **{total_customer_orders:,} orders** "
        "during the selected period. Select a state bar to explore its city distribution, product categories and payment preferences."
    )

# ==============================================
# ORDER & DELIVERY ANALYTICS
# ==============================================

if page == "🚚 Order & Delivery Analytics":

    # ==========================================
    # PAGE HEADER (shared date filter is in sidebar)
    # ==========================================

    st.title("🚚 Order & Delivery Analytics")
    st.caption(f"Showing data from {start_date} to {end_date}" if start_date and end_date else "Select a date or date range in the sidebar.")

    st.divider()

    # Check whether both dates are selected
    if start_date is None or end_date is None:
        st.warning("Please select a date or a date range.")
    else:

        # ==========================================
        # DATABASE QUERIES
        # ==========================================

        with engine.connect() as conn:

            # --------------------------------------
            # 1. TOTAL ORDERS
            # --------------------------------------

            total_orders = conn.execute(
                text("""
                    SELECT COUNT(*)
                    FROM olist_orders_dataset
                    WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                """),
                {
                    "start_date": start_date,
                    "end_date": end_date
                }
            ).scalar() or 0

            # --------------------------------------
            # 2. DELIVERED ORDERS
            # --------------------------------------

            delivered_orders = conn.execute(
                text("""
                    SELECT COUNT(*)
                    FROM olist_orders_dataset
                    WHERE order_status = 'delivered'
                    AND order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                """),
                {
                    "start_date": start_date,
                    "end_date": end_date
                }
            ).scalar() or 0

            # --------------------------------------
            # 3. CANCELLED ORDERS
            # --------------------------------------

            cancelled_orders = conn.execute(
                text("""
                    SELECT COUNT(*)
                    FROM olist_orders_dataset
                    WHERE order_status = 'canceled'
                    AND order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                """),
                {
                    "start_date": start_date,
                    "end_date": end_date
                }
            ).scalar() or 0

            # --------------------------------------
            # 4. AVERAGE DELIVERY DAYS
            # --------------------------------------

            avg_delivery_days = conn.execute(
                text("""
                    SELECT ROUND(AVG(delivery_days), 2)
                    FROM olist_orders_dataset
                    WHERE delivery_days IS NOT NULL
                    AND order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                """),
                {
                    "start_date": start_date,
                    "end_date": end_date
                }
            ).scalar()

            # --------------------------------------
            # 5. ORDER STATUS DISTRIBUTION
            # --------------------------------------

            order_status_df = pd.read_sql(
                text("""
                    SELECT
                        order_status,
                        COUNT(*) AS total
                    FROM olist_orders_dataset
                    WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY order_status
                    ORDER BY total DESC
                """),
                conn,
                params={
                    "start_date": start_date,
                    "end_date": end_date
                }
            )

            # --------------------------------------
            # 6. DELIVERY STATUS DISTRIBUTION
            # --------------------------------------

            delivery_status_df = pd.read_sql(
                text("""
                    SELECT
                        delivery_status,
                        COUNT(*) AS total
                    FROM olist_orders_dataset
                    WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY delivery_status
                    ORDER BY total DESC
                """),
                conn,
                params={
                    "start_date": start_date,
                    "end_date": end_date
                }
            )

            # --------------------------------------
            # 7. MONTHLY ORDERS TREND
            # --------------------------------------

            monthly_orders_df = pd.read_sql(
                text("""
                    SELECT
                        DATE_FORMAT(
                            order_purchase_timestamp, '%Y-%m'
                        ) AS month,
                        COUNT(*) AS total_orders
                    FROM olist_orders_dataset
                    WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY DATE_FORMAT(
                        order_purchase_timestamp, '%Y-%m'
                    )
                    ORDER BY month
                """),
                conn,
                params={
                    "start_date": start_date,
                    "end_date": end_date
                }
            )

            # --------------------------------------
            # 8. DELIVERY STATUS INSIGHTS DATA
            # --------------------------------------

            delivery_counts = conn.execute(
                text("""
                    SELECT
                        delivery_status,
                        COUNT(*) AS total
                    FROM olist_orders_dataset
                    WHERE order_purchase_timestamp >= :start_date AND order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY delivery_status
                """),
                {
                    "start_date": start_date,
                    "end_date": end_date
                }
            ).fetchall()

        # ==========================================
        # CALCULATIONS FOR KPIs & INSIGHTS
        # ==========================================

        delivery_data = {
            row.delivery_status: row.total
            for row in delivery_counts
        }

        delayed_orders = delivery_data.get("Late", 0)

        delay_percentage = (
            (delayed_orders / total_orders) * 100
            if total_orders > 0 else 0
        )

        cancellation_percentage = (
            (cancelled_orders / total_orders) * 100
            if total_orders > 0 else 0
        )

        avg_delivery_display = (
            f"{avg_delivery_days:.2f}"
            if avg_delivery_days is not None
            else "N/A"
        )

        # ==========================================
        # KPI ROW
        # ==========================================

        st.subheader("📊 Key Performance Indicators")

        k1, k2, k3, k4 = st.columns(4)

        with k1:
            st.metric(
                "📦 Total Orders",
                f"{total_orders:,}"
            )

        with k2:
            st.metric(
                "✅ Delivered Orders",
                f"{delivered_orders:,}"
            )

        with k3:
            st.metric(
                "❌ Cancelled Orders",
                f"{cancelled_orders:,}"
            )

        with k4:
            st.metric(
                "🚚 Avg Delivery Days",
                avg_delivery_display
            )

        st.divider()

        selected_order_month = None

        # ==========================================
        # CHART 1 - ORDER STATUS DISTRIBUTION
        # Static chart only; chart selection/drill-down is disabled.
        # ==========================================

        st.subheader("📊 Order Status Distribution")

        if not order_status_df.empty:
            order_status_fig = px.bar(
                order_status_df, x="order_status", y="total", text="total",
                color="total", color_continuous_scale="Blues",
                labels={"order_status": "Order Status", "total": "Orders"}
            )
            order_status_fig.update_layout(
                height=380, showlegend=False, coloraxis_showscale=False
            )
            order_status_fig.update_traces(textposition="outside")
            st.plotly_chart(
                order_status_fig, use_container_width=True,
                key="order_status_distribution_static"
            )
        else:
            st.info("No order status data available.")

        st.divider()

        # ==========================================
        # CHART 2 - DELIVERY STATUS DISTRIBUTION
        # Static chart only; chart selection/drill-down is disabled.
        # ==========================================

        st.subheader("🚚 Delivery Status Distribution")

        if not delivery_status_df.empty:
            delivery_status_fig = px.bar(
                delivery_status_df, x="delivery_status", y="total", text="total",
                color="total", color_continuous_scale="Teal",
                labels={"delivery_status": "Delivery Status", "total": "Orders"}
            )
            delivery_status_fig.update_layout(
                height=380, showlegend=False, coloraxis_showscale=False
            )
            delivery_status_fig.update_traces(textposition="outside")
            st.plotly_chart(
                delivery_status_fig, use_container_width=True,
                key="delivery_status_distribution_static"
            )
        else:
            st.info("No delivery status data available.")

        # CHART 3 - MONTHLY ORDERS TREND
        # ==========================================

        st.subheader("📈 Monthly Orders Trend")

        if not monthly_orders_df.empty:

            monthly_order_fig = px.line(
                monthly_orders_df, x="month", y="total_orders", markers=True,
                labels={"month": "Month", "total_orders": "Orders"}
            )
            monthly_order_fig.update_layout(height=380, xaxis_title="Month", yaxis_title="Orders")
            monthly_order_event = st.plotly_chart(
                monthly_order_fig, use_container_width=True,
                key="order_month_click", on_select="rerun", selection_mode="points"
            )
            selected_order_month = get_selected_plotly_value(monthly_order_event, "x")

        else:
            st.info("No monthly order data available.")

        st.divider()

        # ==========================================
        # ==========================================
        # MONTHLY ORDER TREND DRILL-DOWN
        # ==========================================

        if selected_order_month:
            st.divider()
            st.subheader(f"🔎 Monthly Order Details: {selected_order_month}")
            with engine.connect() as conn:
                month_status_df = pd.read_sql(
                    text("""
                        SELECT order_status, COUNT(DISTINCT order_id) AS orders
                        FROM olist_orders_dataset
                        WHERE DATE_FORMAT(order_purchase_timestamp, '%Y-%m') = :month
                        GROUP BY order_status ORDER BY orders DESC
                    """), conn, params={"month": selected_order_month}
                )
                month_location_df = pd.read_sql(
                    text("""
                        SELECT c.customer_state, COUNT(DISTINCT o.order_id) AS orders,
                               ROUND(AVG(o.delivery_days), 2) AS avg_delivery_days
                        FROM olist_orders_dataset o
                        INNER JOIN olist_customers_dataset c ON o.customer_id = c.customer_id
                        WHERE DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') = :month
                        GROUP BY c.customer_state ORDER BY orders DESC LIMIT 10
                    """), conn, params={"month": selected_order_month}
                )
            st.markdown("**Order status mix for this month**")
            chosen = show_selectable_dataframe(month_status_df, "order_month_status_rows")
            if chosen:
                st.session_state["od_pending_detail"] = {
                    "filters": {"month": selected_order_month, "order_status": chosen.get("order_status")},
                    "title": "Selected Monthly Order Status Details"
                }
            st.markdown("**Top states and delivery performance for this month**")
            chosen = show_selectable_dataframe(month_location_df, "order_month_state_rows")
            if chosen:
                st.session_state["od_pending_detail"] = {
                    "filters": {"month": selected_order_month, "customer_state": chosen.get("customer_state")},
                    "title": "Selected Monthly State Order Details"
                }

        # SELECTED STATE / CHART DRILL-DOWN RECORDS
        # ==========================================

        pending_detail = st.session_state.get("od_pending_detail")
        if pending_detail:
            render_order_level_details(
                pending_detail.get("filters", {}), start_date, end_date,
                pending_detail.get("title", "Selected State Order Details"),
                enable_order_delivery_filters=False
            )

        # ==========================================
        # INDEPENDENT ORDER & DELIVERY FILTER SEARCH
        # Shown after Selected State Order Details and before Business Insights.
        # ==========================================

        render_order_delivery_filter_panel(start_date, end_date)

        # This search is independent: it does not require a selected chart row
        # or View Details. It searches the full global-date-range dataset.
        if st.session_state.get("od_filters_applied", False):
            render_order_level_details(
                {}, start_date, end_date,
                "Filtered Order & Delivery Records",
                enable_order_delivery_filters=True,
                render_visuals=True
            )

        st.divider()

        # ==========================================
        # BUSINESS INSIGHTS
        # ==========================================

        st.subheader("💡 Business Insights")

        if total_orders > 0:

            # Find peak ordering month
            if not monthly_orders_df.empty:

                peak_month = monthly_orders_df.loc[
                    monthly_orders_df["total_orders"].idxmax(),
                    "month"
                ]

                peak_orders = monthly_orders_df["total_orders"].max()

            else:
                peak_month = "N/A"
                peak_orders = 0

            st.info(f"""
            📌 **Order Performance**

            - Total orders received: {total_orders:,}
            - Successfully delivered orders: {delivered_orders:,}
            - Average delivery time: {avg_delivery_display} days.

            📌 **Delivery Performance**

            - Delayed orders: {delayed_orders:,}
            - Delayed order percentage: {delay_percentage:.2f}%

            📌 **Cancellation Performance**

            - Cancelled orders: {cancelled_orders:,}
            - Cancellation percentage: {cancellation_percentage:.2f}%

            📌 **Monthly Performance**

            - Peak ordering month: {peak_month}
            - Orders during peak month: {peak_orders:,}
            """)

        else:
            st.warning("No orders found for the selected date range.")

        st.divider()


# ====================================================
# PRODUCT & SELLER ANALYTICS
# ====================================================

if page == "🛍️ Product & Seller Analytics":
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    st.title("🛍️ Product & Seller Analytics")
    st.caption(f"Showing data from {start_date} to {end_date}")

    @st.cache_data(ttl=300, show_spinner=False, max_entries=8)
    def load_product_seller_items(start, end):
        with engine.connect() as conn:
            return pd.read_sql(text("""
                SELECT oi.order_id, oi.order_item_id, oi.product_id, oi.seller_id,
                       o.order_purchase_timestamp AS purchase_date,
                       COALESCE(t.product_category_name_english,p.product_category_name,'Unknown') AS category,
                       COALESCE(s.seller_city,'Unknown') AS seller_city,
                       COALESCE(s.seller_state,'Unknown') AS seller_state,
                       oi.price, oi.freight_value, oi.total_amount AS revenue
                FROM olist_order_items_dataset oi
                JOIN olist_orders_dataset o ON o.order_id=oi.order_id
                LEFT JOIN olist_products_dataset p ON p.product_id=oi.product_id
                LEFT JOIN product_category_name_translation t ON t.product_category_name=p.product_category_name
                LEFT JOIN olist_sellers_dataset s ON s.seller_id=oi.seller_id
                WHERE o.order_status='delivered'
                  AND o.order_purchase_timestamp >= :start_date
                  AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
            """), conn, params={"start_date":start,"end_date":end})

    if start_date is None or end_date is None:
        st.warning("Please select a date or date range.")
    else:
        with st.spinner("Loading product and seller data..."):
            base = load_product_seller_items(start_date, end_date)
        if base.empty:
            st.info("No delivered orders for this date range.")
        else:
            base["revenue"] = pd.to_numeric(base["revenue"], errors="coerce").fillna(0)
            base["purchase_date"] = pd.to_datetime(base["purchase_date"])
            scope = f"{start_date}_{end_date}"
            applied_key = "ps_applied_" + scope
            def reset_ps():
                for field in ("product_id", "seller_id", "category"):
                    st.session_state["ps_"+field+scope] = []
                st.session_state["ps_rank"+scope] = 10
                st.session_state.pop(applied_key, None)
            st.subheader("Product & Seller Filters")
            st.button("Reset filters", key="ps_reset"+scope, on_click=reset_ps)
            with st.form("ps_form"+scope):
                cols = st.columns(2)
                selections = {}
                for i,(field,label) in enumerate([("product_id","Product ID"),("seller_id","Seller ID"),("category","Product Category")]):
                    with cols[i%2]:
                        selections[field] = st.multiselect(label, sorted(base[field].dropna().unique().tolist()), key="ps_"+field+scope)
                with cols[1]:
                    rank = st.selectbox("Top revenue sellers / ranking size", [5,10,20,50], index=1, key="ps_rank"+scope)
                if st.form_submit_button("Apply Filters", type="primary"):
                    st.session_state[applied_key] = (selections,rank)
            filters, n = st.session_state.get(applied_key, ({},10))
            df = base.copy()
            for field, values in filters.items():
                if values:
                    df = df[df[field].isin(values)]
            if df.empty:
                st.info("No records match the selected filters.")
            else:
                def aggregate(data, fields):
                    return data.groupby(fields, dropna=False).agg(items_sold=("order_id","size"), orders=("order_id","nunique"), revenue=("revenue","sum")).reset_index()
                sellers = aggregate(df,["seller_id","seller_city","seller_state"])
                products = aggregate(df,["product_id","category"])
                cats = aggregate(df,["category"])
                sellers["seller_label"] = sellers.seller_city + ", " + sellers.seller_state + " · " + sellers.seller_id.astype(str).str[:12]
                products["product_label"] = products.category + " · " + products.product_id.astype(str).str[:12]
                revenue = df.revenue.sum()
                st.subheader("Key Performance Indicators")
                for col,(label,value) in zip(st.columns(3),[("Total Revenue",f"R$ {revenue:,.2f}"),("Total Orders",f"{df.order_id.nunique():,}"),("Items Sold",f"{len(df):,}")]):
                    col.metric(label,value)
                for col,(label,value) in zip(st.columns(3),[("Active Products",df.product_id.nunique()),("Active Sellers",df.seller_id.nunique()),("Average Item Value",f"R$ {revenue/len(df):,.2f}")]):
                    col.metric(label,value)
                for col,(label,value) in zip(st.columns(3),[("Top Category",cats.nlargest(1,"items_sold").iloc[0].category),("Top Seller by Orders",sellers.nlargest(1,"orders").iloc[0].seller_id),("Top Revenue Seller",sellers.nlargest(1,"revenue").iloc[0].seller_id)]):
                    col.metric(label,str(value))
                st.caption("Delivered orders only. Revenue uses total_amount, including freight. Top N limits ranking visuals, not KPIs or records.")
                top = sellers.nlargest(n,"revenue")
                top_products = products.nlargest(100,"revenue")
                chart_filters = {}
                def plot(fig,key,field=None):
                    fig.update_layout(height=420, margin=dict(l=20,r=20,t=35,b=30))
                    if field:
                        event = st.plotly_chart(fig,use_container_width=True,key=key+scope+str(filters)+str(n),on_select="rerun",selection_mode="points")
                        points = event.selection.points
                        values = [p.get("customdata",[])[0] for p in points if p.get("customdata")]
                        if values:
                            chart_filters[field] = values
                    else:
                        st.plotly_chart(fig,use_container_width=True,key=key+scope)
                a,b = st.columns(2)
                with a:
                    st.markdown("#### Category Revenue")
                    plot(px.treemap(cats,path=["category"],values="revenue",hover_data=["items_sold","orders"]),"ps_tree")
                    st.markdown("#### Category Demand")
                    plot(px.bar(cats.nlargest(n,"items_sold").sort_values("items_sold"),x="items_sold",y="category",orientation="h",custom_data=["category"]),"ps_demand","category")
                with b:
                    st.markdown("#### Top Sellers by Revenue")
                    plot(px.bar(top.sort_values("revenue"),x="revenue",y="seller_label",orientation="h",custom_data=["seller_id"],hover_data=["seller_id","orders","items_sold"]),"ps_seller","seller_id")
                    st.markdown("#### Top Products by Items Sold")
                    plot(px.bar(products.nlargest(n,"items_sold").sort_values("items_sold"),x="items_sold",y="product_label",orientation="h",custom_data=["product_id"],hover_data=["product_id","revenue","orders"]),"ps_product","product_id")
                a,b = st.columns(2)
                with a:
                    st.markdown("#### Product Performance")
                    plot(px.scatter(top_products,x="items_sold",y="revenue",size="orders",color="category",hover_data=["product_id"],custom_data=["product_id"]),"ps_bubble")
                    st.caption("Up to 100 highest-revenue products; bubble size = distinct orders.")
                with b:
                    st.markdown("#### Revenue Trend")
                    trend = df.copy()
                    trend["period"] = trend.purchase_date.dt.to_period("D" if (end_date-start_date).days<=31 else "M").dt.start_time
                    group = "seller_id" if filters.get("seller_id") else "product_id" if filters.get("product_id") else None
                    if group:
                        trend = trend.groupby(["period",group],as_index=False).revenue.sum()
                        plot(px.line(trend,x="period",y="revenue",color=group,markers=True),"ps_trend")
                    else:
                        plot(px.line(trend.groupby("period",as_index=False).revenue.sum(),x="period",y="revenue",markers=True),"ps_trend")
                a,b = st.columns(2)
                with a:
                    st.markdown("#### Seller Product Portfolio")
                    portfolio = aggregate(df[df.seller_id.isin(top.seller_id)],["seller_id","category","product_id"])
                    portfolio = portfolio.merge(sellers[["seller_id","seller_label"]],on="seller_id",how="left")
                    portfolio = portfolio.nlargest(300,"revenue")
                    plot(px.sunburst(portfolio,path=["seller_label","category","product_id"],values="revenue"),"ps_sun")
                    st.caption("Up to 300 highest-revenue seller/category/product combinations among ranked sellers.")
                with b:
                    st.markdown("#### Seller & Category Revenue")
                    heat = df[df.seller_id.isin(top.seller_id) & df.category.isin(cats.nlargest(10,"revenue").category)].pivot_table(index="seller_id",columns="category",values="revenue",aggfunc="sum",fill_value=0)
                    heat.index = heat.index.map(sellers.set_index("seller_id").seller_label)
                    plot(go.Figure(go.Heatmap(z=heat.values,x=heat.columns.tolist(),y=heat.index.tolist(),colorscale="Teal",colorbar=dict(title="R$"))),"ps_heat")
                st.markdown("#### Seller Revenue Contribution (Pareto)")
                pareto = sellers.sort_values("revenue",ascending=False).copy()
                pareto["cumulative_pct"] = pareto.revenue.cumsum()/revenue*100 if revenue else 0
                pareto = pareto.head(n)
                fig = make_subplots(specs=[[{"secondary_y":True}]])
                fig.add_trace(go.Bar(x=pareto.seller_label,y=pareto.revenue,name="Revenue"),secondary_y=False)
                fig.add_trace(go.Scatter(x=pareto.seller_label,y=pareto.cumulative_pct,name="Cumulative %",mode="lines+markers"),secondary_y=True)
                fig.update_yaxes(title_text="Revenue (R$)",secondary_y=False)
                fig.update_yaxes(title_text="Cumulative % of all filtered revenue",range=[0,100],secondary_y=True)
                plot(fig,"ps_pareto")
                st.caption("Cumulative percentage uses all filtered sellers as denominator, including sellers outside the displayed ranking.")
                st.subheader("Product & Seller Detailed Analysis")
                detail = df
                for field,values in chart_filters.items():
                    detail = detail[detail[field].isin(values)]
                st.caption("Select points in the category demand, seller revenue or top products charts to narrow this table. Clear chart selections to restore it.")
                summary = aggregate(detail,["product_id","seller_id","category","seller_city","seller_state"]).sort_values("revenue",ascending=False)
                summary["average_item_value"] = summary.revenue/summary.items_sold
                search = st.text_input("Search product or seller ID",key="ps_search"+scope).strip()
                if search:
                    summary = summary[summary.product_id.astype(str).str.contains(search,case=False,regex=False) | summary.seller_id.astype(str).str.contains(search,case=False,regex=False)]
                chosen = show_selectable_dataframe(summary,"ps_summary"+str(filters)+str(chart_filters)+search,height=420)
                st.download_button("Download summary CSV",summary.to_csv(index=False).encode("utf-8-sig"),"product_seller_summary.csv",key="ps_download"+scope)
                if chosen:
                    render_order_level_details({"product_id":chosen["product_id"],"seller_id":chosen["seller_id"],"category":chosen["category"],"order_status":"delivered"},start_date,end_date,"Selected Product & Seller Orders")

# ====================================================
# PAYMENT & REVIEW ANALYTICS
# ====================================================

if page == "💳 Payment & Review Analytics":

    # ------------------------------------------------
    # HEADER (shared date filter is in sidebar)
    # ------------------------------------------------

    st.title("💳 Payment & Review Analytics")
    st.caption(f"Showing data from {start_date} to {end_date}" if start_date and end_date else "Select a date or date range in the sidebar.")

    st.divider()

    if start_date is None or end_date is None:
        st.warning("Please select a date or a date range.")
    else:
        params = {"start_date": start_date, "end_date": end_date}

        # ------------------------------------------------
        # DATABASE QUERIES
        # ------------------------------------------------

        with engine.connect() as conn:

            # Average customer review score
            average_review = conn.execute(
                text("""
                    SELECT ROUND(AVG(r.review_score), 2)
                    FROM olist_order_reviews_dataset r
                    INNER JOIN olist_orders_dataset o
                        ON r.order_id = o.order_id
                    WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                """), params
            ).scalar()

            # Most frequently used payment method, measured by orders
            most_used_payment_df = pd.read_sql(
                text("""
                    SELECT
                        p.payment_type,
                        COUNT(DISTINCT p.order_id) AS order_count
                    FROM olist_order_payments_dataset p
                    INNER JOIN olist_orders_dataset o
                        ON p.order_id = o.order_id
                    WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY p.payment_type
                    ORDER BY order_count DESC
                    LIMIT 1
                """), conn, params=params
            )

            # EMI = credit-card orders with more than one installment
            emi_percentage = conn.execute(
                text("""
                    SELECT
                        100.0 * COUNT(DISTINCT CASE
                            WHEN p.payment_installments > 1 THEN p.order_id
                        END) / NULLIF(COUNT(DISTINCT p.order_id), 0)
                    FROM olist_order_payments_dataset p
                    INNER JOIN olist_orders_dataset o
                        ON p.order_id = o.order_id
                    WHERE p.payment_type = 'credit_card'
                    AND o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                """), params
            ).scalar()

            # Review score distribution
            review_distribution_df = pd.read_sql(
                text("""
                    SELECT
                        r.review_score,
                        COUNT(*) AS review_count
                    FROM olist_order_reviews_dataset r
                    INNER JOIN olist_orders_dataset o
                        ON r.order_id = o.order_id
                    WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY r.review_score
                    ORDER BY r.review_score
                """), conn, params=params
            )

            # Payment method distribution by distinct orders
            payment_distribution_df = pd.read_sql(
                text("""
                    SELECT
                        p.payment_type,
                        COUNT(DISTINCT p.order_id) AS order_count
                    FROM olist_order_payments_dataset p
                    INNER JOIN olist_orders_dataset o
                        ON p.order_id = o.order_id
                    WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    GROUP BY p.payment_type
                    ORDER BY order_count DESC
                """), conn, params=params
            )

            # Average review score for orders using each payment method.
            # DISTINCT avoids counting an order twice for the same method.
            review_by_payment_df = pd.read_sql(
                text("""
                    SELECT
                        payment_orders.payment_type,
                        ROUND(AVG(payment_orders.review_score), 2)
                            AS average_review
                    FROM (
                        SELECT DISTINCT
                            p.order_id,
                            p.payment_type,
                            r.review_score
                        FROM olist_order_payments_dataset p
                        INNER JOIN olist_order_reviews_dataset r
                            ON p.order_id = r.order_id
                        INNER JOIN olist_orders_dataset o
                            ON p.order_id = o.order_id
                        WHERE o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                    ) AS payment_orders
                    GROUP BY payment_orders.payment_type
                    ORDER BY average_review DESC
                """), conn, params=params
            )

        # ------------------------------------------------
        # KPI DISPLAY
        # ------------------------------------------------

        st.subheader("📊 Key Performance Indicators")

        average_review_display = (
            f"{average_review:.2f} / 5"
            if average_review is not None else "N/A"
        )
        most_used_payment = (
            str(most_used_payment_df.iloc[0]["payment_type"])
                .replace("_", " ").title()
            if not most_used_payment_df.empty else "N/A"
        )
        emi_display = (
            f"{float(emi_percentage):.1f}%"
            if emi_percentage is not None else "N/A"
        )

        k1, k2, k3 = st.columns(3)

        with k1:
            st.metric("⭐ Average Review", average_review_display)

        with k2:
            st.metric("💳 Most Used Payment", most_used_payment)

        with k3:
            st.metric("📆 EMI Percentage", emi_display)
            st.caption("Credit-card orders paid in multiple installments")

        st.divider()

        selected_review_score = None
        selected_payment_method = None

        # ------------------------------------------------
        # CHART 1 - REVIEW DISTRIBUTION
        # ------------------------------------------------

        st.subheader("⭐ Review Distribution")

        if not review_distribution_df.empty:
            review_distribution_df["review_score"] = (
                review_distribution_df["review_score"].astype(str) + " Star"
            )
            fig_reviews = px.bar(
                review_distribution_df,
                x="review_score",
                y="review_count",
                text="review_count",
                color="review_count",
                color_continuous_scale="Blues",
                labels={
                    "review_score": "Customer Rating",
                    "review_count": "Number of Reviews"
                }
            )
            fig_reviews.update_layout(
                height=420,
                showlegend=False,
                coloraxis_showscale=False,
                xaxis_title="Customer Rating",
                yaxis_title="Number of Reviews"
            )
            fig_reviews.update_traces(textposition="outside")
            review_event = st.plotly_chart(
                fig_reviews, use_container_width=True,
                key="review_score_click", on_select="rerun", selection_mode="points"
            )
            selected_review_score = get_selected_plotly_value(review_event, "x")
        else:
            st.info("No review data available for the selected date range.")

        st.divider()

        # ------------------------------------------------
        # CHART 2 - PAYMENT DISTRIBUTION
        # ------------------------------------------------

        st.subheader("💳 Payment Distribution")

        if not payment_distribution_df.empty:
            payment_distribution_df["payment_label"] = (
                payment_distribution_df["payment_type"]
                .str.replace("_", " ").str.title()
            )
            fig_payments = px.pie(
                payment_distribution_df,
                names="payment_label",
                values="order_count",
                hole=0.45,
                labels={
                    "payment_label": "Payment Method",
                    "order_count": "Orders"
                }
            )
            fig_payments.update_layout(height=450)
            st.plotly_chart(fig_payments, use_container_width=True)
            payment_click_fig = px.bar(
                payment_distribution_df,
                x="payment_label", y="order_count", text="order_count",
                color="order_count", color_continuous_scale="Teal",
                labels={"payment_label": "Payment Method", "order_count": "Orders"}
            )
            payment_click_fig.update_layout(height=330, showlegend=False, coloraxis_showscale=False)
            payment_click_fig.update_traces(textposition="outside")
            st.caption("Select a payment method below to view its location and installment details.")
            payment_event = st.plotly_chart(
                payment_click_fig, use_container_width=True,
                key="payment_method_click", on_select="rerun", selection_mode="points"
            )
            selected_payment_method = get_selected_plotly_value(payment_event, "x")
        else:
            st.info("No payment data available for the selected date range.")

        st.divider()

        # ------------------------------------------------
        # CHART 3 - REVIEW BY PAYMENT TYPE
        # ------------------------------------------------

        st.subheader("⭐ Average Review by Payment Type")

        if not review_by_payment_df.empty:
            review_by_payment_df["payment_label"] = (
                review_by_payment_df["payment_type"]
                .str.replace("_", " ").str.title()
            )
            fig_review_payment = px.bar(
                review_by_payment_df.sort_values("average_review"),
                x="average_review",
                y="payment_label",
                orientation="h",
                text="average_review",
                color="average_review",
                color_continuous_scale="Teal",
                labels={
                    "average_review": "Average Review Score (out of 5)",
                    "payment_label": "Payment Method"
                }
            )
            fig_review_payment.update_layout(
                height=420,
                showlegend=False,
                coloraxis_showscale=False,
                xaxis_title="Average Review Score (out of 5)",
                yaxis_title="Payment Method",
                xaxis_range=[0, 5]
            )
            fig_review_payment.update_traces(
                texttemplate="%{x:.2f}",
                textposition="outside"
            )
            st.plotly_chart(fig_review_payment, use_container_width=True)
            chosen = show_selectable_dataframe(review_by_payment_df[["payment_type", "average_review"]], "review_by_payment_rows", height=220)
            if chosen:
                method_value = str(chosen.get("payment_type", ""))
                render_order_level_details({"payment_type": method_value}, start_date, end_date, "Selected Payment Method Review Orders")
        else:
            st.info("No review and payment data available for the selected date range.")

        # ------------------------------------------------
        # INTERACTIVE PAYMENT / REVIEW DRILL-DOWN
        # ------------------------------------------------

        if selected_payment_method or selected_review_score:
            st.divider()
            st.subheader("🔎 Payment & Review Drill-down")
            with engine.connect() as conn:
                if selected_payment_method:
                    payment_method_value = str(selected_payment_method).lower().replace(" ", "_")
                    st.markdown(f"**Selected payment method: {str(selected_payment_method).title()}**")
                    payment_locations = pd.read_sql(
                        text("""
                            SELECT c.customer_state,
                                   COUNT(DISTINCT p.order_id) AS orders,
                                   ROUND(SUM(p.payment_value), 2) AS payment_value,
                                   ROUND(AVG(p.payment_installments), 2) AS avg_installments
                            FROM olist_order_payments_dataset p
                            INNER JOIN olist_orders_dataset o ON p.order_id = o.order_id
                            INNER JOIN olist_customers_dataset c ON o.customer_id = c.customer_id
                            WHERE p.payment_type = :payment_type
                              AND o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                            GROUP BY c.customer_state ORDER BY orders DESC LIMIT 10
                        """), conn,
                        params={"payment_type": payment_method_value, "start_date": start_date, "end_date": end_date}
                    )
                    st.markdown("**Top states using this payment method**")
                    chosen = show_selectable_dataframe(payment_locations, "payment_state_rows")
                    if chosen:
                        render_order_level_details({"payment_type": payment_method_value, "customer_state": chosen.get("customer_state")}, start_date, end_date, "Selected Payment Method Orders")
                    st.info("Business action: test a payment-specific offer in high-volume locations and compare order conversion, average order value and payment mix against a baseline.")
                if selected_review_score:
                    try:
                        review_score_value = int(str(selected_review_score).split()[0])
                    except (ValueError, IndexError):
                        review_score_value = None
                    if review_score_value is not None:
                        st.markdown(f"**Selected review score: {review_score_value} star(s)**")
                        review_categories = pd.read_sql(
                            text("""
                                SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') AS category,
                                       COUNT(DISTINCT r.review_id) AS reviews,
                                       ROUND(AVG(r.review_score), 2) AS average_score
                                FROM olist_order_reviews_dataset r
                                INNER JOIN olist_orders_dataset o ON r.order_id = o.order_id
                                INNER JOIN olist_order_items_dataset oi ON o.order_id = oi.order_id
                                INNER JOIN olist_products_dataset p ON oi.product_id = p.product_id
                        LEFT JOIN product_category_name_translation t ON p.product_category_name = t.product_category_name
                                WHERE r.review_score = :score
                                  AND o.order_purchase_timestamp >= :start_date AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
                                GROUP BY COALESCE(t.product_category_name_english, p.product_category_name, 'Unknown') ORDER BY reviews DESC LIMIT 10
                            """), conn,
                            params={"score": review_score_value, "start_date": start_date, "end_date": end_date}
                        )
                        st.markdown("**Categories associated with this review score**")
                        chosen = show_selectable_dataframe(review_categories, "review_category_rows")
                        if chosen:
                            render_order_level_details({"review_score": review_score_value, "category": chosen.get("category")}, start_date, end_date, "Selected Review Category Orders")
                        if review_score_value <= 2:
                            st.warning("Business action: investigate low-rated categories and their sellers, delivery performance and review comments before investing in more promotion.")
                        elif review_score_value >= 4:
                            st.success("Business action: identify high-rated products and sellers that may be suitable for customer retention campaigns.")

        st.caption(
            "EMI percentage is calculated among credit-card orders only. "
            "An order is counted as EMI when payment_installments is greater than 1. "
            "Payment distribution counts distinct orders for each payment method."
        )

# ====================================================
# BUSINESS INSIGHTS & RECOMMENDATIONS (new, independent page)
# ====================================================

@st.cache_data(ttl=300, show_spinner=False, max_entries=1)
def bi_load_data():
    """Read only the fields needed for annual analysis; no schema changes.

    Load separately at their native grain to avoid item x payment x review
    multiplication. The Olist dataset is small enough to cache these projections.
    """
    queries = {
        "orders": """
            SELECT order_id, customer_id, order_purchase_timestamp AS purchase_date,
                   order_status, delivery_status
            FROM olist_orders_dataset
            WHERE order_purchase_timestamp IS NOT NULL AND order_id IS NOT NULL
        """,
        "items": """
            SELECT order_id, order_item_id, product_id, seller_id,
                   price, freight_value, total_amount
            FROM olist_order_items_dataset
            WHERE order_id IS NOT NULL
        """,
        "customers": """
            SELECT customer_id, customer_unique_id FROM olist_customers_dataset
            WHERE customer_id IS NOT NULL
        """,
        "products": """
            SELECT product_id, product_category_name FROM olist_products_dataset
            WHERE product_id IS NOT NULL
        """,
        "translations": """
            SELECT product_category_name, product_category_name_english
            FROM product_category_name_translation
            WHERE product_category_name IS NOT NULL
        """,
        "reviews": """
            SELECT order_id, AVG(review_score) AS review_score
            FROM olist_order_reviews_dataset
            WHERE order_id IS NOT NULL AND review_score BETWEEN 1 AND 5
            GROUP BY order_id
        """,
    }
    with engine.connect() as conn:
        frames = {k: pd.read_sql(text(sql), conn) for k, sql in queries.items()}
    return bi_prepare_data(frames)


def bi_prepare_data(frames):
    """Keep one record per order and item; preserve unmatched products."""
    orders = frames["orders"].copy()
    orders["purchase_date"] = pd.to_datetime(orders["purchase_date"], errors="coerce")
    orders = orders.dropna(subset=["order_id", "purchase_date"]).drop_duplicates("order_id")
    for field in ("order_status", "delivery_status"):
        orders[field] = orders[field].fillna("").astype(str).str.strip().str.lower().str.replace("_", " ", regex=False)
    customers = frames["customers"].dropna(subset=["customer_id", "customer_unique_id"]).drop_duplicates("customer_id")
    orders = orders.merge(customers, on="customer_id", how="left", validate="many_to_one")
    reviews = frames["reviews"].drop_duplicates("order_id")
    orders = orders.merge(reviews, on="order_id", how="left", validate="one_to_one")
    orders["review_score"] = pd.to_numeric(orders["review_score"], errors="coerce")
    orders["review_score"] = orders["review_score"].where(orders["review_score"].between(1, 5))
    orders["delivered"] = orders.order_status.eq("delivered")
    orders["canceled"] = orders.order_status.isin(["canceled", "cancelled"])
    orders["delivery_known"] = orders.delivered & orders.delivery_status.isin(["early", "on time", "late"])
    orders["late"] = orders.delivery_known & orders.delivery_status.eq("late")

    items = frames["items"].copy()
    # Only deduplicate item keys that are present. Null item IDs are not assumed identical.
    keyed = items.order_item_id.notna()
    items = pd.concat([items.loc[keyed].drop_duplicates(["order_id", "order_item_id"]),
                       items.loc[~keyed]], ignore_index=True)
    items = items[items.order_id.isin(orders.order_id)].copy()
    for col in ["price", "freight_value", "total_amount"]:
        items[col] = pd.to_numeric(items[col], errors="coerce")
    items["gross_value"] = items.total_amount.combine_first(items.price + items.freight_value)

    products = frames["products"].dropna(subset=["product_id"]).drop_duplicates("product_id")
    translations = frames["translations"].dropna(subset=["product_category_name"]).drop_duplicates("product_category_name")
    products = products.merge(translations, on="product_category_name", how="left", validate="many_to_one")
    products["category"] = products.product_category_name_english.fillna(products.product_category_name).fillna("Unknown")
    items = items.merge(products[["product_id", "category"]], on="product_id", how="left", validate="many_to_one")
    items["category"] = items.category.fillna("Unknown")

    totals = items.groupby("order_id").gross_value.sum(min_count=1).rename("gross_value")
    orders = orders.merge(totals, left_on="order_id", right_index=True, how="left", validate="one_to_one")
    # Treat missing seller IDs as unknown attribution, not a single seller.
    seller_counts = items.groupby("order_id").seller_id.agg(
        seller_count="nunique", seller_missing=lambda x: x.isna().any()
    )
    orders = orders.merge(seller_counts, left_on="order_id", right_index=True, how="left", validate="one_to_one")
    orders["single_seller"] = orders.seller_count.eq(1) & orders.seller_missing.eq(False)
    first = (orders.loc[orders.delivered & orders.customer_unique_id.notna()]
             .groupby("customer_unique_id").purchase_date.min().rename("first_delivered"))
    orders = orders.merge(first, left_on="customer_unique_id", right_index=True, how="left", validate="many_to_one")
    return orders, items


def bi_periods(coverage, year, comparison, matched):
    """Align month/day boundaries across the two observed date ranges."""
    from calendar import monthrange
    def boundary(y, month_day):
        month, day = month_day
        return date(int(y), month, min(day, monthrange(int(y), month)[1]))
    a = coverage[year]
    if comparison is None:
        return a, None
    b = coverage[comparison]
    if not matched:
        return a, b
    start_md = max((a[0].month, a[0].day), (b[0].month, b[0].day))
    end_md = min((a[1].month, a[1].day), (b[1].month, b[1].day))
    # Use Feb 28 for both periods when only one year has Feb 29.
    if start_md == (2, 29) or end_md == (2, 29):
        if any(monthrange(int(y), 2)[1] == 28 for y in (year, comparison)):
            if start_md == (2, 29):
                start_md = (2, 28)
            if end_md == (2, 29):
                end_md = (2, 28)
    aa = (max(a[0], boundary(year, start_md)), min(a[1], boundary(year, end_md)))
    bb = (max(b[0], boundary(comparison, start_md)), min(b[1], boundary(comparison, end_md)))
    if start_md > end_md or aa[0] > aa[1] or bb[0] > bb[1]:
        return None, None
    if [(d.month, d.day) for d in aa] != [(d.month, d.day) for d in bb]:
        return None, None
    return aa, bb


def bi_slice(orders, items, bounds):
    start, end = bounds
    mask = (orders.purchase_date >= pd.Timestamp(start)) & (orders.purchase_date < pd.Timestamp(end) + pd.Timedelta(days=1))
    selected = orders.loc[mask].copy()
    return selected, items[items.order_id.isin(selected.order_id)].copy()


def bi_rate(numerator, denominator):
    return 100.0 * numerator / denominator if denominator else float("nan")


def bi_change(current, prior):
    return 100.0 * (current - prior) / prior if pd.notna(prior) and prior > 0 and pd.notna(current) else float("nan")


def bi_metrics(orders, bounds):
    delivered = orders[orders.delivered]
    canceled = orders[orders.canceled]
    valid_delivery = orders[orders.delivery_known]
    reviewed = delivered[delivered.review_score.notna()]
    identified = delivered.dropna(subset=["customer_unique_id"])
    customer_counts = identified.groupby("customer_unique_id").order_id.nunique()
    known_value = delivered.gross_value.notna().sum()
    return {
        "orders": len(orders),
        "delivered": len(delivered),
        "revenue": delivered.gross_value.sum(),
        "known_value": int(known_value),
        "aov": delivered.gross_value.mean(),
        "canceled": len(canceled),
        "cancel_rate": bi_rate(len(canceled), len(orders)),
        "cancel_value": canceled.gross_value.sum(),
        "cancel_known": int(canceled.gross_value.notna().sum()),
        "late": int(orders.late.sum()),
        "delivery_known": len(valid_delivery),
        "late_rate": bi_rate(int(orders.late.sum()), len(valid_delivery)),
        "late_value": orders.loc[orders.late, "gross_value"].sum(),
        "late_known": int(orders.loc[orders.late, "gross_value"].notna().sum()),
        "review": reviewed.review_score.mean(),
        "reviewed": len(reviewed),
        "positive_pct": bi_rate(int(reviewed.review_score.ge(4).sum()), len(reviewed)),
        "negative_pct": bi_rate(int(reviewed.review_score.le(2).sum()), len(reviewed)),
        "customers": len(customer_counts),
        "repeat": int(customer_counts.ge(2).sum()),
        "repeat_pct": bi_rate(int(customer_counts.ge(2).sum()), len(customer_counts)),
        "returning": identified.loc[identified.first_delivered.lt(pd.Timestamp(bounds[0])), "customer_unique_id"].nunique(),
    }


def bi_sellers(orders, items, minimum):
    # Sales are attributed at item level; service outcomes at single-seller order level.
    delivered_ids = orders.loc[orders.delivered, "order_id"]
    all_links = items.dropna(subset=["seller_id"])[["seller_id", "order_id"]].drop_duplicates()
    linked = all_links.merge(orders[["order_id", "single_seller", "delivered", "canceled",
                                    "delivery_known", "late", "review_score"]], on="order_id", validate="many_to_one")
    single = linked[linked.single_seller].copy()
    single["rated"] = single.review_score.where(single.delivered)
    service = single.groupby("seller_id").agg(
        service_orders=("order_id", "size"), known_delivery=("delivery_known", "sum"),
        late_orders=("late", "sum"), canceled_orders=("canceled", "sum"),
        reviewed_orders=("rated", "count"), average_review=("rated", "mean")
    )
    sellers = all_links.groupby("seller_id").order_id.nunique().rename("linked_orders").to_frame()
    sales = items[items.order_id.isin(delivered_ids)].dropna(subset=["seller_id"])
    sales = sales.groupby("seller_id").agg(delivered_orders=("order_id", "nunique"), revenue=("gross_value", "sum"))
    sellers = sellers.join(sales).join(service)
    count_fields = ["delivered_orders", "service_orders", "known_delivery", "late_orders", "canceled_orders", "reviewed_orders"]
    sellers[count_fields] = sellers[count_fields].fillna(0).astype(int)
    sellers["revenue"] = sellers.revenue.fillna(0)
    sellers["late_pct"] = 100 * sellers.late_orders / sellers.known_delivery.where(sellers.known_delivery.gt(0))
    sellers["cancel_pct"] = 100 * sellers.canceled_orders / sellers.service_orders.where(sellers.service_orders.gt(0))
    cutoff = sellers.loc[sellers.revenue.gt(0), "revenue"].quantile(.75)
    review_risk = sellers.reviewed_orders.ge(minimum) & sellers.average_review.lt(3.5)
    late_risk = sellers.known_delivery.ge(minimum) & sellers.late_pct.gt(15)
    cancel_risk = sellers.service_orders.ge(minimum) & sellers.cancel_pct.gt(5)
    risk = review_risk | late_risk | cancel_risk
    enough = sellers.reviewed_orders.ge(minimum) & sellers.known_delivery.ge(minimum) & sellers.service_orders.ge(minimum)
    good = enough & sellers.average_review.ge(4.5) & sellers.late_pct.le(5) & sellers.cancel_pct.le(1)
    sellers["action"] = "Monitor / improve"
    sellers.loc[~enough, "action"] = "Insufficient evidence"
    sellers.loc[good, "action"] = "Recognize"
    sellers.loc[risk, "action"] = "Investigate"
    sellers.loc[risk & sellers.revenue.ge(cutoff) & sellers.revenue.gt(0), "action"] = "Priority review"
    sellers["reason"] = ""
    for mask, reason in [(review_risk, "Low review score; "), (late_risk, "High late-delivery rate; "), (cancel_risk, "High cancellation rate; ")]:
        sellers.loc[mask, "reason"] += reason
    sellers.loc[good, "reason"] = "High reviews and strong service"
    sellers.loc[sellers.action.eq("Insufficient evidence"), "reason"] = "Below minimum sample in one or more measures"
    sellers.loc[sellers.action.eq("Monitor / improve"), "reason"] = "No threshold breached; recognition criteria not all met"
    return sellers.reset_index().sort_values("revenue", ascending=False)


def bi_sales_groups(orders, items, fields):
    data = items[items.order_id.isin(orders.loc[orders.delivered, "order_id"])]
    data = data.dropna(subset=fields)
    return data.groupby(fields).agg(
        item_rows=("order_id", "size"), orders=("order_id", "nunique"),
        revenue=("gross_value", "sum")
    ).reset_index()


def bi_compare_groups(current, previous, fields):
    if previous is None:
        return current.sort_values("revenue", ascending=False)
    result = current.merge(previous[fields + ["revenue"]].rename(columns={"revenue": "prior_revenue"}),
                           on=fields, how="outer")
    for f in ["revenue", "prior_revenue", "orders", "item_rows"]:
        result[f] = result[f].fillna(0)
    result["growth_pct"] = 100 * (result.revenue - result.prior_revenue) / result.prior_revenue.where(result.prior_revenue.gt(0))
    result["revenue_change"] = result.revenue - result.prior_revenue
    return result.sort_values("revenue", ascending=False)


def bi_money(value):
    return f"R$ {value:,.2f}" if pd.notna(value) else "N/A"


def bi_percent(value):
    return f"{value:.1f}%" if pd.notna(value) else "N/A"


def bi_delta(value):
    return f"{value:+.1f}%" if pd.notna(value) else None


def bi_monthly(orders, label):
    d = orders[orders.delivered].copy()
    d["month"] = d.purchase_date.dt.month
    d = d.groupby("month").gross_value.sum().reset_index()
    d["year"] = str(label)
    return d


def bi_recommendations(current, previous, sellers, categories, comparable):
    recommendations = []
    if previous is not None and comparable:
        growth = bi_change(current["revenue"], previous["revenue"])
        if pd.notna(growth):
            action = "Protect successful categories and confirm that service capacity can support demand." if growth >= 0 else "Investigate categories with falling sales, then review assortment, availability and pricing."
            recommendations.append(("Revenue performance", f"Delivered gross sales changed {growth:+.1f}% against the comparable period. {action}"))
        for metric, label, advice in [
            ("cancel_rate", "Cancellation rate", "Review order availability, payment confirmation and cancellation reasons."),
            ("late_rate", "Late-delivery rate", "Review carrier handoff, promised dates and logistics routes."),
            ("repeat_pct", "Repeat purchase rate", "Consider customer retention campaigns and review repeat-purchase patterns."),
        ]:
            a, b = current[metric], previous[metric]
            if pd.notna(a) and pd.notna(b):
                change = a - b
                adverse = change > 0 if metric != "repeat_pct" else change < 0
                if adverse:
                    recommendations.append((label, f"Changed {change:+.1f} percentage points. {advice}"))
    if current["canceled"]:
        recommendations.append(("Recover sales opportunities", f"{current['canceled']:,} canceled orders; {bi_money(current['cancel_value'])} in recorded item value across {current['cancel_known']:,} of them. Investigate the causes; this is not a confirmed accounting loss."))
    if current["late"]:
        recommendations.append(("Improve delivery reliability", f"{current['late']:,} late delivered orders ({bi_percent(current['late_rate'])} of known delivery outcomes). Prioritize carriers, regions and seller handoff diagnosis; late sales are not automatically lost revenue."))
    for status, heading, advice in [
        ("Priority review", "High-value seller risk", "Start with these sellers; investigate evidence with logistics and customer support before any formal warning."),
        ("Investigate", "Seller service improvement", "Review individual order records and agree improvement plans where responsibility is established."),
        ("Recognize", "Seller appreciation", "Consider appreciation, retention or visibility for these sellers with strong observed service."),
    ]:
        n = int(sellers.action.eq(status).sum())
        if n:
            recommendations.append((heading, f"{n:,} seller(s) meet the proposed {status.lower()} rule. {advice}"))
    if current["reviewed"] and pd.notna(current["negative_pct"]):
        recommendations.append(("Customer satisfaction", f"{bi_percent(current['negative_pct'])} of reviewed delivered orders have average scores of 2 or below. Examine feedback and service issues; review data may not represent all customers."))
    if current["customers"]:
        recommendations.append(("Customer retention", f"{current['repeat']:,} identified customers bought in at least two delivered orders within the period ({bi_percent(current['repeat_pct'])}). Test retention and cross-sell offers where appropriate."))
    ranked = categories[categories.category.ne("Unknown")]
    if not ranked.empty and current["revenue"] > 0:
        top = ranked.iloc[0]
        if top.revenue > 0:
            recommendations.append(("Category strategy", f"{top.category} leads known categories at {bi_money(top.revenue)} in gross sales. Review margin, demand and service quality before increasing investment."))
    return recommendations


def render_business_insights():
    st.title("💡 Business Insights & Recommendations")
    st.caption("Year-wise decision support • Sales, operational risk, seller performance and customer loyalty")
    st.info("This page uses independent year filters. The shared sidebar date range still controls your existing analytics modules.")
    try:
        with st.spinner("Loading annual business data..."):
            orders, items = bi_load_data()
    except Exception:
        st.error("Business insight data could not be loaded. Check the existing MySQL connection and table/column names, then try again.")
        return
    if orders.empty:
        st.warning("No dated orders were found in MySQL.")
        return
    ranges = orders.groupby(orders.purchase_date.dt.year).purchase_date.agg(["min", "max"])
    coverage = {int(y): (r["min"].date(), r["max"].date()) for y, r in ranges.iterrows()}
    years = sorted(coverage, reverse=True)
    col1, col2, col3 = st.columns(3)
    year = col1.selectbox("Analysis year", years, key="bi_year")
    other_years = [y for y in years if y != year]
    compare = col2.selectbox("Comparison year", other_years + [None],
                             format_func=lambda x: str(x) if x is not None else "No comparison",
                             key=f"bi_compare_{year}")
    mode = col3.selectbox("Comparison period", ["Equivalent observed dates", "Full observed year"],
                          key="bi_compare_mode")
    matched = mode == "Equivalent observed dates"
    bounds, prior_bounds = bi_periods(coverage, year, compare, matched)
    if bounds is None:
        st.warning("The selected years have no matching calendar-date window. Choose another year or Full observed year.")
        return
    st.caption(f"{year}: {bounds[0]:%d %b %Y} – {bounds[1]:%d %b %Y}" +
               (f"  |  {compare}: {prior_bounds[0]:%d %b %Y} – {prior_bounds[1]:%d %b %Y}" if prior_bounds else ""))
    if prior_bounds and not matched:
        st.warning("Full observed years may have unequal coverage. Differences are descriptive, not a like-for-like growth comparison.")
    st.caption("Coverage is based on first and last recorded purchase dates; it does not guarantee that every day is complete.")

    current_orders, current_items = bi_slice(orders, items, bounds)
    prior_orders, prior_items = bi_slice(orders, items, prior_bounds) if prior_bounds else (None, None)
    m = bi_metrics(current_orders, bounds)
    p = bi_metrics(prior_orders, prior_bounds) if prior_bounds else None
    comparable = bool(p is not None and matched)
    if current_orders.empty:
        st.warning("No orders in the selected period.")
        return
    delta = lambda field: bi_delta(bi_change(m[field], p[field])) if p is not None else None
    pp_delta = lambda field: f"{m[field]-p[field]:+.1f} pp" if p is not None and pd.notna(m[field]) and pd.notna(p[field]) else None
    st.subheader("Business performance")
    a, b, c, d = st.columns(4)
    a.metric("Delivered gross sales", bi_money(m["revenue"]), delta("revenue"))
    b.metric("Total orders", f"{m['orders']:,}", delta("orders"))
    c.metric("Cancellation rate", bi_percent(m["cancel_rate"]), pp_delta("cancel_rate"), delta_color="inverse")
    d.metric("Late delivery rate", bi_percent(m["late_rate"]), pp_delta("late_rate"), delta_color="inverse")
    a, b, c, d = st.columns(4)
    a.metric("Delivered orders", f"{m['delivered']:,}", delta("delivered"))
    b.metric("Average delivered order value", bi_money(m["aov"]), delta("aov"))
    c.metric("Potential canceled sales value", bi_money(m["cancel_value"]) if m["cancel_known"] or not m["canceled"] else "N/A")
    d.metric("Repeat customer rate", bi_percent(m["repeat_pct"]), pp_delta("repeat_pct"))
    st.caption("Gross sales = recorded item price + freight charged on delivered orders (not Olist net revenue). "
               f"Value available for {m['known_value']:,}/{m['delivered']:,} delivered orders and "
               f"{m['cancel_known']:,}/{m['canceled']:,} canceled orders. "
               "Late rate uses delivered orders with known delivery status; repeat rate uses identified delivered customers. "
               "Deltas compare the selected date windows.")
    monthly = bi_monthly(current_orders, year)
    if p is not None:
        monthly = pd.concat([monthly, bi_monthly(prior_orders, compare)], ignore_index=True)
    if not monthly.empty:
        month_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        monthly["Month"] = monthly.month.map(dict(enumerate(month_labels, 1)))
        fig = px.line(monthly, x="Month", y="gross_value", color="year", markers=True,
                      category_orders={"Month": month_labels},
                      labels={"gross_value": "Delivered gross sales (R$)", "year": "Year"},
                      title="Monthly delivered sales comparison")
        st.plotly_chart(fig, use_container_width=True, key="bi_monthly_chart")
    else:
        st.info("No delivered sales for the selected period.")

    minimum = st.selectbox("Minimum orders for seller service assessment", [10, 20, 30, 50, 100], index=2,
                           key="bi_min_sample", help="Applied separately to each service metric, not to sales.")
    sellers = bi_sellers(current_orders, current_items, minimum)
    if p is not None:
        prior_sellers = bi_sellers(prior_orders, prior_items, minimum)
        sellers = sellers.merge(prior_sellers[["seller_id", "revenue"]].rename(columns={"revenue": "prior_revenue"}),
                                on="seller_id", how="left")
        sellers["prior_revenue"] = sellers.prior_revenue.fillna(0)
        sellers["growth_pct"] = 100 * (sellers.revenue - sellers.prior_revenue) / sellers.prior_revenue.where(sellers.prior_revenue.gt(0))
    categories = bi_compare_groups(bi_sales_groups(current_orders, current_items, ["category"]),
                                   bi_sales_groups(prior_orders, prior_items, ["category"]) if p is not None else None,
                                   ["category"])

    st.subheader("Recommended business actions")
    recs = bi_recommendations(m, p, sellers, categories, comparable)
    if recs:
        for heading, message in recs:
            st.markdown(f"**{heading}** — {message}")
    else:
        st.info("Not enough evidence for a specific recommendation for this period.")
    st.caption("Recommendations are transparent, rule-based decision support, not predictions or automatic disciplinary decisions.")
    financial_tab, seller_tab, product_tab, customer_tab = st.tabs(
        ["Sales & profit scenario", "Seller action plan", "Product & category strategy", "Customer satisfaction & loyalty"]
    )
    with financial_tab:
        st.subheader("Sales opportunity and operational risk")
        a, b, c = st.columns(3)
        a.metric("Recorded canceled sales value", bi_money(m["cancel_value"]) if m["cancel_known"] or not m["canceled"] else "N/A")
        b.metric("Gross sales on late orders", bi_money(m["late_value"]) if m["late_known"] or not m["late"] else "N/A")
        c.metric("Average delivered order value", bi_money(m["aov"]))
        st.caption("Missing canceled item values are excluded. Many canceled orders may have no item records. "
                   "Late-order sales were delivered; they represent service risk, not lost sales. Do not add these values as accounting losses.")
        if p is not None:
            comparison_df = pd.DataFrame({
                "Metric": ["Delivered gross sales (R$)", "Recorded canceled sales value (R$)", "Late-order sales (R$)", "Cancellation rate (%)", "Late rate (%)"],
                str(year): [m["revenue"], m["cancel_value"] if m["cancel_known"] or not m["canceled"] else None, m["late_value"] if m["late_known"] or not m["late"] else None, m["cancel_rate"], m["late_rate"]],
                str(compare): [p["revenue"], p["cancel_value"] if p["cancel_known"] or not p["canceled"] else None, p["late_value"] if p["late_known"] or not p["late"] else None, p["cancel_rate"], p["late_rate"]]
            })
            st.dataframe(comparison_df.round(2), hide_index=True, use_container_width=True)
        st.divider()
        st.subheader("Estimated profit / loss scenario")
        st.warning("Illustrative what-if model only. Olist does not provide actual product costs, seller margins, platform commission, expenses, taxes or refund costs. This is not actual profit or a forecast.")
        c1, c2, c3 = st.columns(3)
        product_cost = c1.number_input("Assumed product cost (% of gross sales)", 0.0, 150.0, 70.0, 1.0, key="bi_cogs")
        fulfillment_cost = c2.number_input("Assumed logistics / fulfillment (%)", 0.0, 150.0, 10.0, 1.0, key="bi_logistics")
        other_cost = c3.number_input("Assumed other expenses (%)", 0.0, 150.0, 10.0, 1.0, key="bi_other")
        cost_rate = product_cost + fulfillment_cost + other_cost
        scenario_years = [(year, m)] + ([(compare, p)] if p is not None else [])
        scenarios = pd.DataFrame([
            {"Year": str(y), "Gross sales": x["revenue"], "Assumed total costs": x["revenue"] * cost_rate / 100,
             "Estimated result": x["revenue"] * (1 - cost_rate / 100)}
            for y, x in scenario_years
        ])
        a, b, c = st.columns(3)
        a.metric("Assumed total costs", bi_money(scenarios.iloc[0]["Assumed total costs"]))
        b.metric("Estimated scenario profit / loss", bi_money(scenarios.iloc[0]["Estimated result"]))
        c.metric("Estimated scenario margin", bi_percent(100 - cost_rate) if m["revenue"] > 0 else "N/A")
        st.dataframe(scenarios.round(2), use_container_width=True, hide_index=True)
        chart = scenarios.melt(id_vars="Year", var_name="Measure", value_name="Amount (R$)")
        st.plotly_chart(px.bar(chart, x="Year", y="Amount (R$)", color="Measure", barmode="group",
                              title="Gross sales, assumed costs and estimated result"), use_container_width=True, key="bi_scenario_chart")
        st.caption("Formula: gross sales − assumed costs. The same cost percentages apply to both years. Change the assumptions to demonstrate break-even or a loss; avoid double-counting expenses.")

    with seller_tab:
        st.subheader("Seller recognition and improvement plan")
        st.caption("Seller sales use their own delivered item value. Service uses only linked single-seller orders; orders without seller links cannot be attributed. Delivery and reviews can reflect carriers, product quality and marketplace operations, not just sellers.")
        with st.expander("How seller recommendations are classified"):
            st.markdown(f"""
- **Recognize:** at least {minimum} eligible observations for each metric, average review ≥ 4.5/5, late rate ≤ 5%, cancellation rate ≤ 1%.
- **Investigate:** average review below 3.5, late rate above 15%, or cancellation rate above 5%, with at least {minimum} observations for the breached metric.
- **Priority review:** investigation criteria plus gross sales in the top revenue quartile of positive-sales sellers.
- **Insufficient evidence:** no supported risk rule and not enough observations for all recognition metrics.
- **Monitor / improve:** sufficient observations but neither recognition nor investigation criteria met.

These editable sample sizes and illustrative thresholds are project rules, not Olist policies. Investigate causes before deciding whether feedback or formal action is justified.
""")
        if sellers.empty:
            st.info("No seller-linked orders in this period.")
        else:
            counts = sellers.action.value_counts()
            a, b, c, d = st.columns(4)
            a.metric("Recognize", int(counts.get("Recognize", 0)))
            b.metric("Investigate", int(counts.get("Investigate", 0)))
            c.metric("Priority review", int(counts.get("Priority review", 0)))
            d.metric("Insufficient evidence", int(counts.get("Insufficient evidence", 0)))
            status = ["Recognize", "Monitor / improve", "Investigate", "Priority review", "Insufficient evidence"]
            dist = counts.reindex(status, fill_value=0).rename("Sellers").rename_axis("Action").reset_index()
            st.plotly_chart(px.bar(dist, x="Action", y="Sellers", color="Action", title="Seller action categories",
                                  color_discrete_map={"Recognize": "#15803d", "Monitor / improve": "#0284c7",
                                                      "Investigate": "#d97706", "Priority review": "#b91c1c",
                                                      "Insufficient evidence": "#94a3b8"}), use_container_width=True, key="bi_seller_actions")
            s1, s2 = st.columns(2)
            chosen_status = s1.multiselect("Recommendation filter", status, key="bi_seller_status")
            chosen_id = s2.selectbox("Find a seller ID", ["All sellers"] + sellers.seller_id.astype(str).tolist(), key="bi_seller_id")
            view = sellers.copy()
            if chosen_status:
                view = view[view.action.isin(chosen_status)]
            if chosen_id != "All sellers":
                view = view[view.seller_id.astype(str).eq(chosen_id)]
            st.dataframe(view.round(2), use_container_width=True, hide_index=True, height=420)
            st.download_button("Download seller action plan (CSV)", view.to_csv(index=False).encode("utf-8-sig"),
                               "seller_action_plan.csv", "text/csv", key="bi_seller_csv")
            st.caption("Rates: late orders / known single-seller delivered outcomes; cancellations / linked single-seller orders. Reviews: order-level average of valid scores on delivered single-seller orders. Growth is blank without positive prior sales.")

    with product_tab:
        st.subheader("Category opportunities")
        st.caption("Based on delivered gross item sales and distinct associated orders. A multi-category order can count in multiple categories. Low sales do not establish a loss or poor profitability.")
        top_categories = categories[categories.revenue.gt(0)].head(10)
        if not top_categories.empty:
            st.plotly_chart(px.bar(top_categories.sort_values("revenue"), x="revenue", y="category", orientation="h",
                                  labels={"revenue": "Gross sales (R$)", "category": "Category"},
                                  title="Top 10 categories by delivered gross sales"), use_container_width=True, key="bi_top_categories")
        if p is not None:
            observed = categories[categories.prior_revenue.gt(0)]
            if comparable and not observed.empty:
                declines = observed[observed.revenue_change.lt(0)].nsmallest(10, "revenue_change")
                if not declines.empty:
                    st.plotly_chart(px.bar(declines.sort_values("revenue_change", ascending=False), x="revenue_change", y="category",
                                          orientation="h", labels={"revenue_change": "Sales change (R$)", "category": "Category"},
                                          title="Largest category sales declines (investigate)", color_discrete_sequence=["#c2410c"]),
                                    use_container_width=True, key="bi_category_declines")
        st.dataframe(categories.round(2), hide_index=True, use_container_width=True, height=300)
        st.subheader("Product performance")
        products = bi_compare_groups(bi_sales_groups(current_orders, current_items, ["product_id", "category"]),
                                     bi_sales_groups(prior_orders, prior_items, ["product_id", "category"]) if p is not None else None,
                                     ["product_id", "category"])
        chosen_category = st.selectbox("Product category", ["All categories"] + sorted(products.category.unique().tolist()), key="bi_product_category")
        if chosen_category != "All categories":
            products = products[products.category.eq(chosen_category)]
        chosen_product = st.selectbox("Find a product ID", ["All products"] + products.product_id.astype(str).unique().tolist(), key=f"bi_product_{chosen_category}")
        if chosen_product != "All products":
            products = products[products.product_id.astype(str).eq(chosen_product)]
        if products.empty:
            st.info("No matching product records.")
        else:
            top = products[products.revenue.gt(0)].head(10).copy()
            if not top.empty:
                top["Product"] = top.product_id.astype(str).str[:12]
                st.plotly_chart(px.scatter(top, x="item_rows", y="revenue", color="category", hover_data=["product_id"],
                                            labels={"item_rows": "Delivered item rows", "revenue": "Gross sales (R$)"},
                                            title="Top products: sales volume versus gross value"), use_container_width=True, key="bi_top_products")
            st.dataframe(products.round(2), hide_index=True, use_container_width=True, height=360)
            st.download_button("Download product results (CSV)", products.to_csv(index=False).encode("utf-8-sig"),
                               "product_strategy.csv", "text/csv", key="bi_product_csv")
        st.info("Business action: protect high-demand categories, investigate declining sales using comparable windows, and validate actual margins and stock levels before changing the assortment.")

    with customer_tab:
        st.subheader("Customer experience and repeat purchase")
        a, b, c, d = st.columns(4)
        a.metric("Average delivered-order review", f"{m['review']:.2f} / 5" if pd.notna(m["review"]) else "N/A")
        b.metric("Positive reviewed orders (≥4)", bi_percent(m["positive_pct"]))
        c.metric("Identified delivered customers", f"{m['customers']:,}")
        d.metric("Returning from earlier periods", f"{m['returning']:,}")
        st.caption(f"{m['reviewed']:,} delivered orders with valid reviews, of {m['delivered']:,} total. Scores are averaged per order; satisfaction is a proxy, not a complete survey.")
        a, b = st.columns(2)
        with a:
            review_split = current_orders.loc[current_orders.delivered & current_orders.review_score.notna(), "review_score"]
            review_counts = pd.DataFrame({"Rating band": ["Positive (≥4)", "Neutral (>2 and <4)", "Negative (≤2)"],
                                          "Orders": [int(review_split.ge(4).sum()), int((review_split.gt(2) & review_split.lt(4)).sum()), int(review_split.le(2).sum())]})
            if review_counts.Orders.sum() > 0:
                st.plotly_chart(px.pie(review_counts, values="Orders", names="Rating band", hole=.45,
                                       title="Delivered-order review bands"), use_container_width=True, key="bi_rating_bands")
        with b:
            frequency = pd.DataFrame({"Customer type": ["One delivered order", "2+ delivered orders"],
                                      "Customers": [m["customers"] - m["repeat"], m["repeat"]]})
            if m["customers"]:
                st.plotly_chart(px.bar(frequency, x="Customer type", y="Customers", color="Customer type",
                                       title="Within-period repeat purchasing"), use_container_width=True, key="bi_repeat_customers")
        if p is not None:
            st.dataframe(pd.DataFrame({
                "Metric": ["Identified customers", "Repeat customers", "Repeat customer rate (%)", "Returning from earlier history", "Mean delivered-order review", "Positive review rate (%)"],
                str(year): [m["customers"], m["repeat"], m["repeat_pct"], m["returning"], m["review"], m["positive_pct"]],
                str(compare): [p["customers"], p["repeat"], p["repeat_pct"], p["returning"], p["review"], p["positive_pct"]]
            }).round(2), hide_index=True, use_container_width=True)
        st.subheader("Customers buying the same product again")
        delivered_customers = current_orders.loc[current_orders.delivered, ["order_id", "customer_unique_id"]].dropna()
        purchase = current_items[["order_id", "product_id", "category"]].dropna(subset=["product_id"]).merge(delivered_customers, on="order_id", validate="many_to_one")
        repeat_pairs = purchase.groupby(["customer_unique_id", "product_id", "category"]).order_id.nunique().rename("distinct_orders").reset_index()
        repeat_pairs = repeat_pairs[repeat_pairs.distinct_orders.ge(2)]
        st.metric("Customers repeating the same product", f"{repeat_pairs.customer_unique_id.nunique():,}")
        st.caption("Same customer_unique_id and product_id in at least two different delivered orders during this period; multiple units in a single order do not count as a repeat. Returning customers use earlier delivered history available in MySQL, not lifetime history.")
        if repeat_pairs.empty:
            st.info("No repeated customer/product pairs in this period.")
        else:
            repeats = repeat_pairs.groupby(["product_id", "category"]).agg(repeat_customers=("customer_unique_id", "nunique")).reset_index().sort_values("repeat_customers", ascending=False)
            st.plotly_chart(px.bar(repeats.head(10).assign(Product=lambda x: x.product_id.astype(str).str[:12]),
                                  x="Product", y="repeat_customers", color="category", hover_data=["product_id"],
                                  title="Top products by repeat customers"), use_container_width=True, key="bi_same_product")
            st.dataframe(repeats, hide_index=True, use_container_width=True, height=300)
        st.info("Repeat purchasing can indicate loyalty, but does not prove satisfaction. Use ratings, delivery experience and repeat behavior together when recommending retention actions or reviewing service quality.")


if page == "💡 Business Insights & Recommendations":
    render_business_insights()
