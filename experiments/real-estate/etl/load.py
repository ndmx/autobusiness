"""
Data loading module for Philadelphia Real Estate ETL Pipeline
"""

import pandas as pd
import sqlite3
import logging
import os
from typing import Dict, Any, Optional
from pathlib import Path
import config

logger = logging.getLogger(__name__)

class DataLoader:
    """Handles data loading to various output formats"""
    
    def __init__(self):
        self.output_dir = Path(config.OUTPUT_DIR)
        self.db_path = config.DATABASE_PATH
        self._ensure_output_directory()
        
    def _ensure_output_directory(self):
        """Create output directory if it doesn't exist"""
        self.output_dir.mkdir(exist_ok=True)
    
    def load_to_sqlite(self, df: pd.DataFrame, aggregations: Dict[str, pd.DataFrame]) -> None:
        """
        Load cleaned data and aggregations to SQLite database
        
        Args:
            df: Cleaned real estate data
            aggregations: Dictionary of aggregated DataFrames
        """
        try:
            logger.info(f"Loading data to SQLite database: {self.db_path}")
            
            # Convert Period columns to strings for SQLite compatibility
            df_to_load = df.copy()
            period_cols = ['sale_year_month', 'sale_year_quarter']
            for col in period_cols:
                if col in df_to_load.columns:
                    df_to_load[col] = df_to_load[col].astype(str)
            
            with sqlite3.connect(self.db_path) as conn:
                # Load main cleaned data
                df_to_load.to_sql('real_estate_sales', conn, if_exists='replace', index=False)
                logger.info(f"Loaded {len(df_to_load)} records to real_estate_sales table")
                
                # Load aggregated data
                for period, agg_df in aggregations.items():
                    table_name = f'sales_trends_{period}'
                    agg_df.to_sql(table_name, conn, if_exists='replace', index=False)
                    logger.info(f"Loaded {len(agg_df)} records to {table_name} table")
                
                # Create indexes for better query performance
                self._create_indexes(conn)
                
        except Exception as e:
            logger.error(f"Error loading to SQLite: {e}")
            raise
    
    def _create_indexes(self, conn: sqlite3.Connection) -> None:
        """Create database indexes for better performance"""
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_sales_date ON real_estate_sales(document_date)",
            "CREATE INDEX IF NOT EXISTS idx_sales_zip ON real_estate_sales(zip_code)",
            "CREATE INDEX IF NOT EXISTS idx_sales_price ON real_estate_sales(sale_price)",
            "CREATE INDEX IF NOT EXISTS idx_sales_year ON real_estate_sales(sale_year)",
            "CREATE INDEX IF NOT EXISTS idx_sales_coordinates ON real_estate_sales(lat, lng)"
        ]
        
        for index_sql in indexes:
            conn.execute(index_sql)
        
        logger.info("Created database indexes")
    
    def load_to_csv(self, df: pd.DataFrame, aggregations: Dict[str, pd.DataFrame]) -> None:
        """
        Load data to CSV files
        
        Args:
            df: Cleaned real estate data
            aggregations: Dictionary of aggregated DataFrames
        """
        try:
            # Save main cleaned data
            main_file = self.output_dir / "cleaned_real_estate_sales.csv"
            df.to_csv(main_file, index=False)
            logger.info(f"Saved {len(df)} records to {main_file}")
            
            # Save aggregated data
            for period, agg_df in aggregations.items():
                agg_file = self.output_dir / f"sales_trends_{period}.csv"
                agg_df.to_csv(agg_file, index=False)
                logger.info(f"Saved {len(agg_df)} records to {agg_file}")
                
        except Exception as e:
            logger.error(f"Error saving to CSV: {e}")
            raise
    
    def save_summary_report(self, summary_stats: Dict[str, Any]) -> None:
        """
        Save summary statistics to a report file
        
        Args:
            summary_stats: Dictionary of summary statistics
        """
        try:
            report_file = self.output_dir / "data_summary_report.txt"
            
            with open(report_file, 'w') as f:
                f.write("PHILADELPHIA REAL ESTATE DATA SUMMARY REPORT\n")
                f.write("=" * 50 + "\n\n")
                
                f.write(f"Total Sales Analyzed: {summary_stats['total_sales']:,}\n")
                f.write(f"Date Range: {summary_stats['date_range']['start']} to {summary_stats['date_range']['end']}\n\n")
                
                f.write("PRICE STATISTICS:\n")
                f.write(f"  Median Price: ${summary_stats['price_stats']['median']:,.2f}\n")
                f.write(f"  Mean Price: ${summary_stats['price_stats']['mean']:,.2f}\n")
                f.write(f"  Price Range: ${summary_stats['price_stats']['min']:,.2f} - ${summary_stats['price_stats']['max']:,.2f}\n")
                f.write(f"  Standard Deviation: ${summary_stats['price_stats']['std']:,.2f}\n\n")
                
                f.write("SALES BY ZIP CODE:\n")
                for zip_code, count in summary_stats['zip_code_distribution'].items():
                    f.write(f"  {zip_code}: {count:,} sales\n")
                
                f.write("\nSALES BY YEAR:\n")
                for year, count in summary_stats['yearly_sales_count'].items():
                    f.write(f"  {year}: {count:,} sales\n")
                
                f.write(f"\nArms-Length Sales: {summary_stats['arms_length_percentage']}%\n")
            
            logger.info(f"Saved summary report to {report_file}")
            
        except Exception as e:
            logger.error(f"Error saving summary report: {e}")
            raise
    
    def create_dashboard_data(self, df: pd.DataFrame, aggregations: Dict[str, pd.DataFrame]) -> None:
        """
        Create simplified data files optimized for dashboard consumption
        
        Args:
            df: Cleaned real estate data
            aggregations: Dictionary of aggregated DataFrames
        """
        try:
            # Create monthly price trends by ZIP code (simplified for charts)
            monthly_trends = aggregations.get('monthly', pd.DataFrame())
            
            if not monthly_trends.empty:
                # Reshape for time-series visualization
                chart_data = monthly_trends.pivot_table(
                    index='sale_year_month',
                    columns='zip_code',
                    values='sale_price_median',
                    fill_value=None
                ).reset_index()
                
                chart_file = self.output_dir / "monthly_price_trends.csv"
                chart_data.to_csv(chart_file, index=False)
                logger.info(f"Created dashboard chart data: {chart_file}")
            
            # Create geographic data for mapping
            geo_data = df.groupby('zip_code').agg({
                'lat': 'mean',
                'lng': 'mean',
                'sale_price': ['median', 'count'],
                'sale_year': 'max'
            }).round(6)
            
            geo_data.columns = ['avg_lat', 'avg_lng', 'median_price', 'total_sales', 'latest_year']
            geo_data = geo_data.reset_index()
            
            geo_file = self.output_dir / "zip_code_summary.csv"
            geo_data.to_csv(geo_file, index=False)
            logger.info(f"Created geographic summary data: {geo_file}")
            
            # Recent sales for real-time dashboard section
            recent_sales = df.nlargest(100, 'document_date')[
                ['document_date', 'street_address', 'zip_code', 'sale_price', 'lat', 'lng']
            ]
            
            recent_file = self.output_dir / "recent_sales.csv"
            recent_sales.to_csv(recent_file, index=False)
            logger.info(f"Created recent sales data: {recent_file}")
            
        except Exception as e:
            logger.error(f"Error creating dashboard data: {e}")
            raise
    
    def export_for_visualization(self, df: pd.DataFrame) -> None:
        """
        Export data in formats optimized for visualization tools
        
        Args:
            df: Cleaned real estate data
        """
        try:
            # Export GeoJSON for mapping applications
            if not df[['lat', 'lng']].isnull().all().all():
                geo_df = df.dropna(subset=['lat', 'lng']).copy()
                
                # Create GeoJSON-like structure
                geo_export = geo_df[['lat', 'lng', 'sale_price', 'zip_code', 'document_date', 'street_address']].copy()
                geo_export['document_date'] = geo_export['document_date'].dt.strftime('%Y-%m-%d')
                
                geo_file = self.output_dir / "sales_with_coordinates.csv"
                geo_export.to_csv(geo_file, index=False)
                logger.info(f"Exported geographic data: {geo_file}")
            
            # Export time-series data
            time_series = df.groupby(df['document_date'].dt.to_period('M')).agg({
                'sale_price': ['median', 'mean', 'count'],
                'zip_code': lambda x: list(x.unique())
            }).round(2)
            
            time_series.columns = ['median_price', 'mean_price', 'sales_count', 'zip_codes']
            time_series = time_series.reset_index()
            time_series['document_date'] = time_series['document_date'].astype(str)
            
            ts_file = self.output_dir / "monthly_time_series.csv"
            time_series.to_csv(ts_file, index=False)
            logger.info(f"Exported time-series data: {ts_file}")
            
        except Exception as e:
            logger.error(f"Error exporting visualization data: {e}")
            raise