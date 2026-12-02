"""
Streamlit Dashboard for Philadelphia Real Estate Price Trends
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sqlite3
import numpy as np
from datetime import datetime, timedelta
import config

# Page configuration
st.set_page_config(
    page_title="Philadelphia Real Estate Trends",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 3rem;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 2rem;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #1f77b4;
    }
    .zip-code-header {
        color: #2c3e50;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

@st.cache_data
def load_data():
    """Load data from SQLite database and CSV files"""
    try:
        # Load from SQLite database
        conn = sqlite3.connect(config.DATABASE_PATH)
        
        # Main sales data
        sales_df = pd.read_sql_query("""
            SELECT * FROM real_estate_sales 
            ORDER BY document_date DESC
        """, conn)
        
        # Monthly trends
        monthly_df = pd.read_sql_query("""
            SELECT * FROM sales_trends_monthly 
            ORDER BY sale_year_month
        """, conn)
        
        # Quarterly trends  
        quarterly_df = pd.read_sql_query("""
            SELECT * FROM sales_trends_quarterly 
            ORDER BY sale_year_quarter
        """, conn)
        
        conn.close()
        
        # Load additional CSV files
        try:
            monthly_trends = pd.read_csv("output/monthly_price_trends.csv")
            zip_summary = pd.read_csv("output/zip_code_summary.csv")
            recent_sales = pd.read_csv("output/recent_sales.csv")
        except FileNotFoundError as e:
            st.error(f"CSV file not found: {e}")
            monthly_trends = pd.DataFrame()
            zip_summary = pd.DataFrame()
            recent_sales = pd.DataFrame()
        
        return sales_df, monthly_df, quarterly_df, monthly_trends, zip_summary, recent_sales
    
    except Exception as e:
        st.error(f"Error loading data: {e}")
        return None, None, None, None, None, None

def create_price_trend_chart(monthly_trends, selected_zips):
    """Create interactive price trend chart"""
    if monthly_trends.empty:
        return go.Figure()
    
    fig = go.Figure()
    
    colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b']
    
    for i, zip_code in enumerate(selected_zips):
        if zip_code in monthly_trends.columns:
            fig.add_trace(go.Scatter(
                x=monthly_trends['sale_year_month'],
                y=monthly_trends[zip_code],
                mode='lines+markers',
                name=f'ZIP {zip_code}',
                line=dict(color=colors[i % len(colors)], width=3),
                marker=dict(size=6),
                hovertemplate=f'<b>ZIP {zip_code}</b><br>' +
                             'Date: %{x}<br>' +
                             'Median Price: $%{y:,.0f}<br>' +
                             '<extra></extra>'
            ))
    
    fig.update_layout(
        title="Median Home Prices by ZIP Code Over Time",
        xaxis_title="Date",
        yaxis_title="Median Sale Price ($)",
        hovermode='x unified',
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1
        ),
        height=500
    )
    
    # Format y-axis as currency
    fig.update_layout(yaxis_tickformat='$,.0f')
    
    return fig

def create_sales_volume_chart(monthly_df):
    """Create sales volume chart"""
    if monthly_df.empty:
        return go.Figure()
    
    # Group by month and sum sales count
    volume_data = monthly_df.groupby('sale_year_month')['sale_price_count'].sum().reset_index()
    
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=volume_data['sale_year_month'],
        y=volume_data['sale_price_count'],
        mode='lines+markers',
        fill='tonexty',
        name='Sales Volume',
        line=dict(color='#17becf', width=2),
        marker=dict(size=4)
    ))
    
    fig.update_layout(
        title="Monthly Sales Volume",
        xaxis_title="Date",
        yaxis_title="Number of Sales",
        height=400
    )
    
    return fig

def create_zip_comparison_chart(zip_summary):
    """Create ZIP code comparison chart"""
    if zip_summary.empty:
        return go.Figure()
    
    fig = go.Figure()
    
    # Create bubble chart
    fig.add_trace(go.Scatter(
        x=zip_summary['total_sales'],
        y=zip_summary['median_price'],
        mode='markers+text',
        text=zip_summary['zip_code'],
        textposition='middle center',
        marker=dict(
            size=zip_summary['total_sales'] / 50,  # Scale bubble size
            color=zip_summary['median_price'],
            colorscale='Viridis',
            showscale=True,
            colorbar=dict(title="Median Price ($)"),
            line=dict(width=2, color='white')
        ),
        hovertemplate='<b>ZIP %{text}</b><br>' +
                     'Total Sales: %{x:,.0f}<br>' +
                     'Median Price: $%{y:,.0f}<br>' +
                     '<extra></extra>'
    ))
    
    fig.update_layout(
        title="ZIP Code Comparison: Sales Volume vs. Median Price",
        xaxis_title="Total Sales (2020-2025)",
        yaxis_title="Median Sale Price ($)",
        height=500
    )
    
    fig.update_layout(yaxis_tickformat='$,.0f')
    
    return fig

def create_price_distribution_chart(sales_df, selected_zip):
    """Create price distribution histogram for selected ZIP"""
    if sales_df.empty:
        return go.Figure()
    
    zip_data = sales_df[sales_df['zip_code'] == selected_zip]['sale_price']
    
    fig = go.Figure()
    fig.add_trace(go.Histogram(
        x=zip_data,
        nbinsx=30,
        name=f'ZIP {selected_zip}',
        opacity=0.7,
        marker_color='#1f77b4'
    ))
    
    # Add median line
    median_price = zip_data.median()
    fig.add_vline(
        x=median_price,
        line_dash="dash",
        line_color="red",
        annotation_text=f"Median: ${median_price:,.0f}"
    )
    
    fig.update_layout(
        title=f"Price Distribution - ZIP {selected_zip}",
        xaxis_title="Sale Price ($)",
        yaxis_title="Number of Sales",
        height=400
    )
    
    fig.update_layout(xaxis_tickformat='$,.0f')
    
    return fig

def create_map_visualization(sales_df):
    """Create interactive map of recent sales"""
    if sales_df.empty or 'lat' not in sales_df.columns:
        return go.Figure()
    
    # Filter out missing coordinates
    map_data = sales_df.dropna(subset=['lat', 'lng']).head(500)  # Limit for performance
    
    fig = px.scatter_mapbox(
        map_data,
        lat='lat',
        lon='lng',
        color='sale_price',
        size='sale_price',
        hover_data=['street_address', 'zip_code', 'document_date'],
        color_continuous_scale='Viridis',
        size_max=15,
        zoom=11
    )
    
    fig.update_layout(
        mapbox_style="open-street-map",
        height=600,
        title="Recent Sales Locations"
    )
    
    return fig

def main():
    """Main dashboard function"""
    
    # Header
    st.markdown('<h1 class="main-header">🏠 Philadelphia Real Estate Trends</h1>', unsafe_allow_html=True)
    st.markdown('<p style="text-align: center; font-size: 1.2rem; color: #666;">Southeast Philadelphia Property Price Analysis (2020-2025)</p>', unsafe_allow_html=True)
    
    # Load data
    with st.spinner('Loading data...'):
        sales_df, monthly_df, quarterly_df, monthly_trends, zip_summary, recent_sales = load_data()
    
    if sales_df is None:
        st.error("Failed to load data. Please check if the pipeline has been run.")
        return

    if "likely_arms_length" in sales_df.columns:
        arms_flag = pd.to_numeric(sales_df["likely_arms_length"], errors="coerce").fillna(0).astype(int).astype(bool)
        other_sales = int((~arms_flag).sum())
        sales_df = sales_df.loc[arms_flag].copy()
        st.caption(
            f"Price charts use {len(sales_df):,} arm's-length sales. "
            f"{other_sales:,} other deeds stay out of the medians."
        )
        if not sales_df.empty:
            dated = sales_df.copy()
            dated["document_date"] = pd.to_datetime(dated["document_date"], utc=True, errors="coerce")
            dated = dated.dropna(subset=["document_date", "sale_price", "zip_code"])
            dated["sale_year_month"] = dated["document_date"].dt.strftime("%Y-%m")
            monthly_trends = (
                dated.pivot_table(
                    index="sale_year_month",
                    columns="zip_code",
                    values="sale_price",
                    aggfunc="median",
                )
                .reset_index()
            )
            monthly_df = (
                dated.groupby("sale_year_month")
                .size()
                .reset_index(name="sale_price_count")
            )
    
    # Sidebar controls
    st.sidebar.header("📊 Dashboard Controls")
    
    # ZIP code selection
    available_zips = sorted(sales_df['zip_code'].unique()) if not sales_df.empty else []
    selected_zips = st.sidebar.multiselect(
        "Select ZIP Codes",
        options=available_zips,
        default=available_zips[:4] if available_zips else []
    )
    
    # Date range filter
    if not sales_df.empty:
        min_date = pd.to_datetime(sales_df['document_date']).min().date()
        max_date = pd.to_datetime(sales_df['document_date']).max().date()
        
        date_range = st.sidebar.date_input(
            "Date Range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date
        )
    else:
        date_range = None
    
    # Price range filter
    if not sales_df.empty:
        price_range = st.sidebar.slider(
            "Price Range ($)",
            min_value=int(sales_df['sale_price'].min()),
            max_value=int(sales_df['sale_price'].max()),
            value=(int(sales_df['sale_price'].min()), int(sales_df['sale_price'].max())),
            step=10000,
            format="$%d"
        )
    else:
        price_range = (0, 1000000)
    
    # Apply filters
    if not sales_df.empty and date_range and len(date_range) == 2:
        filtered_df = sales_df[
            (pd.to_datetime(sales_df['document_date']).dt.date >= date_range[0]) &
            (pd.to_datetime(sales_df['document_date']).dt.date <= date_range[1]) &
            (sales_df['sale_price'] >= price_range[0]) &
            (sales_df['sale_price'] <= price_range[1])
        ]
    else:
        filtered_df = sales_df
    
    # Key Metrics
    st.header("📈 Key Metrics")
    
    if not filtered_df.empty:
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            total_sales = len(filtered_df)
            st.metric("Total Sales", f"{total_sales:,}")
        
        with col2:
            median_price = filtered_df['sale_price'].median()
            st.metric("Median Price", f"${median_price:,.0f}")
        
        with col3:
            avg_price = filtered_df['sale_price'].mean()
            st.metric("Average Price", f"${avg_price:,.0f}")
        
        with col4:
            price_growth = calculate_price_growth(filtered_df)
            st.metric("YoY Growth", f"{price_growth:+.1f}%")
    
    # Charts Section
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("📊 Price Trends")
        if selected_zips and not monthly_trends.empty:
            price_chart = create_price_trend_chart(monthly_trends, selected_zips)
            st.plotly_chart(price_chart, use_container_width=True)
        else:
            st.info("Select ZIP codes to view price trends")
    
    with col2:
        st.subheader("📈 Sales Volume")
        if not monthly_df.empty:
            volume_chart = create_sales_volume_chart(monthly_df)
            st.plotly_chart(volume_chart, use_container_width=True)
        else:
            st.info("No sales volume data available")
    
    # ZIP Code Analysis
    st.header("🗺️ Geographic Analysis")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("ZIP Code Comparison")
        if not zip_summary.empty:
            comparison_chart = create_zip_comparison_chart(zip_summary)
            st.plotly_chart(comparison_chart, use_container_width=True)
        else:
            st.info("No ZIP code summary data available")
    
    with col2:
        st.subheader("Price Distribution")
        if selected_zips and not filtered_df.empty:
            selected_zip = st.selectbox("Select ZIP for distribution", selected_zips)
            if selected_zip:
                dist_chart = create_price_distribution_chart(filtered_df, selected_zip)
                st.plotly_chart(dist_chart, use_container_width=True)
        else:
            st.info("Select a ZIP code to view price distribution")
    
    # Map Visualization
    st.header("🗺️ Sales Location Map")
    if not filtered_df.empty and 'lat' in filtered_df.columns:
        map_chart = create_map_visualization(filtered_df)
        st.plotly_chart(map_chart, use_container_width=True)
    else:
        st.info("No location data available for mapping")
    
    # Recent Sales Table
    st.header("🏠 Recent Sales")
    if not recent_sales.empty:
        # Format the data for display
        display_sales = recent_sales.copy()
        if 'sale_price' in display_sales.columns:
            display_sales['sale_price'] = display_sales['sale_price'].apply(lambda x: f"${x:,.0f}")
        if 'document_date' in display_sales.columns:
            display_sales['document_date'] = pd.to_datetime(display_sales['document_date']).dt.strftime('%Y-%m-%d')
        
        st.dataframe(
            display_sales.head(20),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("No recent sales data available")
    
    # Data Summary
    st.header("📋 Data Summary")
    if not zip_summary.empty:
        st.subheader("ZIP Code Overview")
        
        # Format ZIP summary for display
        display_summary = zip_summary.copy()
        if 'median_price' in display_summary.columns:
            display_summary['median_price'] = display_summary['median_price'].apply(lambda x: f"${x:,.0f}")
        
        st.dataframe(
            display_summary,
            use_container_width=True,
            hide_index=True
        )
    
    # Footer
    st.markdown("---")
    st.markdown("*Data source: Philadelphia Open Data | Last updated: {}*".format(
        datetime.now().strftime("%Y-%m-%d %H:%M")
    ))

def calculate_price_growth(df):
    """Calculate year-over-year price growth"""
    if df.empty or 'document_date' not in df.columns:
        return 0.0
    
    try:
        # Get current year and last year median prices
        df['year'] = pd.to_datetime(df['document_date']).dt.year
        current_year = df['year'].max()
        last_year = current_year - 1
        
        current_median = df[df['year'] == current_year]['sale_price'].median()
        last_median = df[df['year'] == last_year]['sale_price'].median()
        
        if pd.notna(current_median) and pd.notna(last_median) and last_median > 0:
            return ((current_median - last_median) / last_median) * 100
        else:
            return 0.0
    except:
        return 0.0

if __name__ == "__main__":
    main()