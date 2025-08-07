import streamlit as st
import requests
import pandas as pd
import plotly.express as px
from datetime import date

# --- ICIS COLORS ---
ICIS_BLUE = "#0091da"
ICIS_GREEN = "#74d600"
ICIS_NAVY = "#00233e"
ICIS_GRAY = "#f3f6f8"
ICIS_TEXT = "#2a2a2a"
ICIS_WHITE = "#ffffff"

# --- STREAMLIT CONFIG ---
st.set_page_config(page_title="ICIS OCM Prices Dashboard", layout="wide")

# --- ICIS BRANDING CSS ---
st.markdown(f"""
    <style>
        body {{background-color: {ICIS_GRAY} !important;}}
        .stApp {{color: {ICIS_TEXT}; font-family: 'Open Sans', Arial, sans-serif;}}
        .stButton > button {{
            background-color: {ICIS_BLUE};
            color: white;
            border-radius: 4px;
            border: none;
            font-weight: 600;
            transition: background 0.2s;
        }}
        .stButton > button:hover {{
            background-color: {ICIS_NAVY};
            color: {ICIS_GREEN};
        }}
        .stTabs [data-baseweb="tab"] {{
            background-color: {ICIS_GRAY};
            color: {ICIS_NAVY};
            font-weight: bold;
            border-radius: 3px 3px 0 0;
            font-family: 'Open Sans', Arial, sans-serif;
        }}
        .stTabs [aria-selected="true"] {{
            background-color: {ICIS_NAVY} !important;
            color: {ICIS_GREEN} !important;
        }}
        .stDataFrame, .stTable {{
            background-color: {ICIS_WHITE};
            color: {ICIS_TEXT};
        }}
        .stDownloadButton button {{
            background-color: {ICIS_GREEN};
            color: {ICIS_NAVY};
            border-radius: 4px;
            border: none;
            font-weight: 600;
        }}
        .stSidebar {{background-color: {ICIS_NAVY};}}
        .stSidebar .css-1d391kg {{color: #fff;}}
        .stHeader, .stSubheader, .stTitle {{
            color: {ICIS_BLUE};
            font-family: 'Open Sans', Arial, sans-serif;
        }}
        h1, h2, h3, h4, h5, h6 {{
            color: {ICIS_BLUE} !important;
            font-family: 'Open Sans', Arial, sans-serif !important;
        }}
        .stMarkdown a {{
            color: {ICIS_BLUE};
            text-decoration: underline;
        }}
        .stMarkdown a:hover {{
            color: {ICIS_GREEN};
        }}
        footer {{visibility: hidden;}}
    </style>
""", unsafe_allow_html=True)

# --- LOGO (optional) ---
st.image("https://www.icis.com/explore/wp-content/themes/icis-explore-theme/assets/images/logo.svg", width=220)

st.title("ICIS OCM Prices Dashboard")

# --- SIDEBAR: AUTH ---
st.sidebar.header("Energy Foresight API Credentials (Required)")
ef_client_id = st.sidebar.text_input("EF Client ID", type="password")
ef_client_secret = st.sidebar.text_input("EF Client Secret", type="password")

# --- SIDEBAR: GNEWS ---
st.sidebar.header("GNews API (Optional for News)")
gnews_api_key = st.sidebar.text_input("GNews API Key", type="password")
gnews_search_default = "OCM gas OR SMP gas OR SAP gas OR NBP gas"
gnews_query = st.sidebar.text_input("News Search Query", value=gnews_search_default)

# --- API HELPERS ---
OCM_BASE = "https://api.icis.com/energy/v1"

def get_bearer_token(client_id, client_secret):
    token_url = "https://api.icis.com/connect/token"
    payload = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    r = requests.post(token_url, data=payload, headers=headers)
    r.raise_for_status()
    return "Bearer " + r.json().get("access_token", "")

def fetch_ocm_prices(token, publication_date=None, from_publication_date=None):
    headers = {"Authorization": token}
    url = OCM_BASE + "/ocmPrices?page[size]=100"
    params = {}
    if publication_date:
        params["filter[publicationDate]"] = publication_date.strftime("%Y-%m-%d")
    if from_publication_date:
        params["filter[fromPublicationDate]"] = from_publication_date.strftime("%Y-%m-%d")
    resp = requests.get(url, headers=headers, params=params)
    resp.raise_for_status()
    data = resp.json()
    records = data.get("data", [])
    while "links" in data and data["links"].get("next"):
        next_url = data["links"]["next"]
        if next_url.startswith("/"):
            next_url = OCM_BASE + next_url
        resp = requests.get(next_url, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        records.extend(data.get("data", []))
    return records

def flatten_ocm_prices(data):
    rows = []
    for d in data:
        attr = d.get("attributes", {})
        rows.append({
            "ID": d.get("id"),
            "Publication Date": attr.get("publicationDate"),
            "Absolute Period Date": attr.get("absolutePeriodDate"),
            "Specification": attr.get("specification"),
            "Price": attr.get("price"),
        })
    return pd.DataFrame(rows)

def fetch_gnews(api_key, query):
    url = f"https://gnews.io/api/v4/search?q={query}&lang=en&token={api_key}"
    try:
        r = requests.get(url)
        r.raise_for_status()
        return r.json().get("articles", [])
    except Exception as e:
        st.warning(f"Could not fetch news: {e}")
        return []

# --- OCM TAB CONTENT ---
st.subheader("OCM Prices")
col1, col2 = st.columns(2)
with col1:
    use_pub_date = st.checkbox("Filter by publicationDate", value=True, key="use_pub_date")
    pub_date = st.date_input("publicationDate", value=date.today(), key="ocm_pub_date")
with col2:
    use_from_pub_date = st.checkbox("Filter by fromPublicationDate", value=False, key="use_from_pub_date")
    from_pub_date = st.date_input("fromPublicationDate", value=date.today(), key="ocm_from_pub_date")

# Set to None if not checked
if not use_pub_date:
    pub_date = None
if not use_from_pub_date:
    from_pub_date = None

if st.button("Fetch OCM Prices", key="fetch_ocm_prices"):
    if not ef_client_id or not ef_client_secret:
        st.warning("Please enter your EF Client ID and Secret.")
        st.stop()
    try:
        with st.spinner("Authenticating..."):
            token = get_bearer_token(ef_client_id, ef_client_secret)
        with st.spinner("Fetching OCM prices..."):
            records = fetch_ocm_prices(
                token,
                publication_date=pub_date,
                from_publication_date=from_pub_date
            )
        with st.expander("DEBUG OCM API Response"):
            st.json(records)
        df = flatten_ocm_prices(records)
        if df.empty:
            st.info("No OCM prices found for the selected filters.")
        else:
            st.dataframe(df, use_container_width=True)
            st.download_button("Download CSV", df.to_csv(index=False), "ocm_prices.csv")
            # Add scatter chart: Absolute Period Date (x) vs. Price (y)
            if (
                "Absolute Period Date" in df.columns and
                "Price" in df.columns and
                "Specification" in df.columns and
                df["Specification"].notna().any()
            ):
                try:
                    df["Absolute Period Date"] = pd.to_datetime(df["Absolute Period Date"])
                    fig = px.scatter(
                        df.sort_values("Absolute Period Date"),
                        x="Absolute Period Date",
                        y="Price",
                        color="Specification",
                        labels={"Price": "Price", "Absolute Period Date": "Absolute Period Date"},
                        color_discrete_sequence=[ICIS_BLUE, ICIS_GREEN, ICIS_NAVY],
                        template=None,  # disables Plotly themes that may override legend styles
                    )
                    fig.update_traces(marker=dict(size=10, opacity=0.8, line=dict(width=2, color=ICIS_NAVY)))
                    fig.update_layout(
                        plot_bgcolor=ICIS_GRAY,
                        paper_bgcolor=ICIS_GRAY,
                        font_family="Open Sans",
                        font_color="#00233e",  # hard-coded navy
                        title_font=dict(size=20, color=ICIS_BLUE),
                        yaxis_title="Price",
                        xaxis_title="Absolute Period Date",
                        showlegend=True,
                        legend_title_text="<b>Specification</b>",
                        legend=dict(
                            font=dict(
                                family="Open Sans, Arial, sans-serif",
                                size=18,
                                color="#00233e",  # hard-coded navy for legend text
                            ),
                            title_font=dict(
                                family="Open Sans, Arial, sans-serif",
                                size=18,
                                color="#00233e",  # hard-coded navy for legend title
                            ),
                            bgcolor=ICIS_GRAY,
                            bordercolor=ICIS_NAVY,
                            borderwidth=1,
                        ),
                    )
                    st.plotly_chart(fig, use_container_width=True)
                except Exception as e:
                    st.warning(f"Scatter chart could not be rendered: {e}")
    except Exception as e:
        st.error(f"Failed to fetch OCM prices: {e}")

# --- GNEWS HEADLINES ---
st.subheader("OCM / SMP / SAP News")
if gnews_api_key:
    articles = fetch_gnews(gnews_api_key, gnews_query)
    if articles:
        for art in articles:
            st.markdown(f"""**[{art.get("title")}]({art.get("url")})**  
            <span style='color: #666;'>{art.get("publishedAt", "")[:10]} | {art.get("source",{}).get("name","")}</span>  
            {art.get("description") or ""}
            """, unsafe_allow_html=True)
    else:
        st.info("No news articles found for your query.")
else:
    st.info("Enter your GNews API key in the sidebar to fetch news on OCM/SMP/SAP.")

# --- FOOTER ---
st.markdown(f"""
---
- <span style="color:{ICIS_NAVY}; font-size:1.1em;"><strong>INTERNAL USE AND FOR DEMO ONLY</strong></span>
- <span style="color:{ICIS_NAVY};">Contact <a href="mailto:tushil.shah@icis.com" style="color:{ICIS_BLUE};">tushil.shah@icis.com</a> for more information</span>
""", unsafe_allow_html=True)