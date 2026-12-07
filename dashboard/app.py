import os
import requests
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Supplier Reconciliation", page_icon="", layout="wide")
st.title("Supplier Stock & Order Reconciliation")
st.caption("Review supplier feeds, inventory exceptions and approval-gated Shopify changes.")
with st.sidebar:
    st.header("Connection")
    api_url = st.text_input("API base URL", os.getenv("API_BASE_URL", "http://localhost:8000")).rstrip("/")
    token = st.text_input("API bearer token", os.getenv("API_AUTH_TOKEN", ""), type="password")
    page = st.radio("Workspace", ["Overview", "Suppliers", "Products", "Exceptions", "Approvals", "Orders", "Logs"])

def api(method, path, **kwargs):
    if not token:
        st.warning("Enter API_AUTH_TOKEN in the sidebar to use protected operations.")
        return None
    try:
        response = requests.request(method, api_url + path, headers={"Authorization": f"Bearer {token}"}, timeout=30, **kwargs)
        if response.status_code >= 400:
            st.error(f"API {response.status_code}: {response.text[:500]}"); return None
        return response.json() if "application/json" in response.headers.get("content-type", "") else response.content
    except requests.RequestException as exc:
        st.error(f"API connection failed: {exc}"); return None

if page == "Overview":
    data = api("GET", "/api/overview")
    if data:
        cols = st.columns(5)
        for col, label, key in zip(cols, ["Suppliers", "Products monitored", "Open exceptions", "Pending approvals", "Paid order risks"], ["suppliers", "products_monitored", "open_exceptions", "pending_approvals", "unfulfillable_paid_orders"]): col.metric(label, data.get(key, 0))
        st.info(f"Last supplier import: {data.get('last_sync') or 'No imports yet'}")
        st.caption("Shopify API access: configured" if data.get("shopify_configured") else "Shopify API access: not configured. The dashboard can still use seeded/local snapshot data.")

elif page == "Suppliers":
    st.subheader("Suppliers")
    data = api("GET", "/api/suppliers")
    if data: st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)
    with st.expander("Add supplier"):
        with st.form("supplier"):
            name = st.text_input("Supplier name"); currency = st.text_input("Currency", "USD"); safety = st.number_input("Safety stock buffer", 0, 100000, 0); reserved = st.number_input("Reserved stock", 0, 100000, 0)
            increase_threshold = st.number_input("Supplier cost increase alert threshold (ratio)", 0.0, 10.0, 0.10, step=0.01); decrease_threshold = st.number_input("Supplier cost decrease alert threshold (ratio)", 0.0, 10.0, 0.10, step=0.01)
            if st.form_submit_button("Create"):
                result = api("POST", "/api/suppliers", data={"name": name, "currency": currency, "safety_stock": safety, "reserved_stock": reserved, "price_increase_threshold": increase_threshold, "price_decrease_threshold": decrease_threshold})
                if result: st.success(f"Created supplier #{result['id']}")
    if data:
        choice = st.selectbox("Supplier for upload/reconciliation", data, format_func=lambda s: f"{s['name']} (#{s['id']})")
        upload = st.file_uploader("Upload supplier CSV or XLSX", type=["csv", "xlsx"])
        if upload and st.button("Import file"):
            result = api("POST", f"/api/suppliers/{choice['id']}/import", files={"file": (upload.name, upload.getvalue(), upload.type or "application/octet-stream")})
            if result: st.json(result)
        if st.button("Run reconciliation"):
            result = api("POST", f"/api/suppliers/{choice['id']}/reconcile")
            if result: st.json(result)
        with st.expander("Add or correct an explicit SKU mapping"):
            with st.form("sku-mapping"):
                supplier_sku = st.text_input("Supplier SKU"); shopify_sku = st.text_input("Exact Shopify SKU")
                if st.form_submit_button("Save mapping"):
                    result = api("POST", f"/api/suppliers/{choice['id']}/mappings", data={"supplier_sku": supplier_sku, "shopify_sku": shopify_sku})
                    if result: st.success(f"Mapped {supplier_sku} → {shopify_sku}")

elif page == "Products":
    data = api("GET", "/api/products")
    if data:
        st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)
        csv_data = api("GET", "/api/reports/products.csv")
        if csv_data: st.download_button("Download product CSV", csv_data, "product-reconciliation.csv", "text/csv")
        xlsx_data = api("GET", "/api/reports/products.xlsx")
        if xlsx_data: st.download_button("Download product Excel", xlsx_data, "product-reconciliation.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.markdown("#### Propose a Shopify selling-price change")
        st.caption("This is a separate operator-entered selling price, never copied from supplier cost. Requires ALLOW_PRICE_UPDATES=true, approval and live-write controls.")
        with st.form("price-proposal"):
            price_sku = st.text_input("Shopify SKU"); proposed_price = st.text_input("Proposed selling price")
            if st.form_submit_button("Submit for approval"):
                result = api("POST", "/api/prices/propose", data={"sku": price_sku, "price": proposed_price})
                if result: st.success(f"Created approval #{result['approval_id']}")
    else: st.info("No Shopify snapshot yet. Run local demo seed or sync a configured Shopify store.")

elif page == "Exceptions":
    data = api("GET", "/api/exceptions")
    if data: st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)
    else: st.info("No open exceptions.")

elif page == "Approvals":
    data = api("GET", "/api/approvals")
    if data:
        st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)
        for item in data:
            with st.container(border=True):
                st.markdown(f"**{item['sku']}** · {item['previous_value']} → **{item['proposed_value']}**")
                st.write(item["reason"])
                c1, c2 = st.columns(2)
                if c1.button("Approve", key=f"approve-{item['id']}"):
                    if api("POST", f"/api/approvals/{item['id']}/decide", data={"decision": "approve", "actor": "dashboard-operator"}): st.rerun()
                if c2.button("Reject", key=f"reject-{item['id']}"):
                    if api("POST", f"/api/approvals/{item['id']}/decide", data={"decision": "reject", "actor": "dashboard-operator"}): st.rerun()
        st.warning("Live writes require approval, an explicit non-dry-run request, DRY_RUN=false and configured Shopify credentials.")
        if st.button("Preview approved inventory actions (dry run)"):
            result = api("POST", "/api/approvals/apply?dry_run=true")
            if result: st.json(result)
        if st.checkbox("I understand this will write approved quantities to Shopify"):
            if st.button("Apply approved updates to Shopify"):
                result = api("POST", "/api/approvals/apply?dry_run=false")
                if result: st.json(result)
    else: st.info("No pending approvals.")

elif page == "Orders":
    orders_data = api("GET", "/api/orders")
    if orders_data: st.dataframe(pd.DataFrame(orders_data), use_container_width=True, hide_index=True)
    else: st.info("No order snapshot is stored yet. Shopify order checks run when Shopify is connected and reconciliation is executed.")
    data = api("GET", "/api/exceptions")
    risks = [e for e in (data or []) if e["type"] == "paid_order_stock_shortage"]
    if risks: st.subheader("Potential sourcing issues"); st.dataframe(pd.DataFrame(risks), use_container_width=True, hide_index=True)
    st.caption("This MVP only flags risks. It never cancels, refunds or modifies paid orders.")

elif page == "Logs":
    data = api("GET", "/api/logs")
    if data: st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)
    else: st.info("No audit or update logs available yet.")
