"""
Data transformation module for Philadelphia Real Estate ETL Pipeline
"""

import pandas as pd
import numpy as np
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import config

logger = logging.getLogger(__name__)

class DataTransformer:
    """Handles data cleaning, filtering, and transformation"""
    
    def __init__(self):
        self.southeast_zips = config.SOUTHEAST_ZIPS
        self.min_price = config.MIN_SALE_PRICE
        self.max_price = config.MAX_SALE_PRICE
        self.document_types = config.DOCUMENT_TYPES
        
    def clean_and_filter(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Clean and filter the raw real estate data
        
        Args:
            df: Raw DataFrame
            
        Returns:
            pd.DataFrame: Cleaned and filtered DataFrame
        """
        logger.info(f"Starting data cleaning with {len(df)} records")
        
        # Create a copy to avoid modifying original
        df_clean = df.copy()
        
        # Filter for Southeast Philadelphia ZIP codes
        df_clean = self._filter_by_geography(df_clean)
        
        # Filter by document type (actual sales only)
        df_clean = self._filter_by_document_type(df_clean)
        
        # Clean price data
        df_clean = self._clean_price_data(df_clean)
        
        # Filter by date range
        df_clean = self._filter_by_date_range(df_clean)
        
        # Clean address and location data
        df_clean = self._clean_location_data(df_clean)
        
        # Add derived fields
        df_clean = self._add_derived_fields(df_clean)
        
        # Remove duplicates
        df_clean = self._remove_duplicates(df_clean)
        
        logger.info(f"Data cleaning complete. {len(df_clean)} records remaining")
        return df_clean
    
    def _filter_by_geography(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter for Southeast Philadelphia ZIP codes"""
        initial_count = len(df)
        
        # Convert ZIP codes to string and handle potential formatting issues
        df['zip_code'] = df['zip_code'].astype(str).str.strip()
        
        # Filter for Southeast ZIP codes
        df_filtered = df[df['zip_code'].isin(self.southeast_zips)].copy()
        
        logger.info(f"Geographic filter: {initial_count} -> {len(df_filtered)} records")
        return df_filtered
    
    def _filter_by_document_type(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter for actual sales (DEED documents only)"""
        initial_count = len(df)
        
        df_filtered = df[df['document_type'].isin(self.document_types)].copy()
        
        logger.info(f"Document type filter: {initial_count} -> {len(df_filtered)} records")
        return df_filtered
    
    def _clean_price_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and validate price data"""
        initial_count = len(df)
        
        # Use total_consideration as primary price field
        df['sale_price'] = df['total_consideration']
        
        # Remove records with missing or invalid prices
        df = df.dropna(subset=['sale_price']).copy()
        
        # Filter out extreme values (likely data errors or non-arm's length sales)
        df = df[
            (df['sale_price'] >= self.min_price) & 
            (df['sale_price'] <= self.max_price)
        ].copy()
        
        # Flag potential non-arm's length sales
        df['likely_arms_length'] = ~(
            (df['sale_price'] < 50000) |  # Very low prices
            (df['sale_price'] % 1000 == 0) |  # Round numbers
            (df['grantees'].str.contains('LLC|CORP|TRUST', case=False, na=False) & 
             df['grantors'].str.contains('LLC|CORP|TRUST', case=False, na=False))  # Entity to entity
        )
        
        logger.info(f"Price filter: {initial_count} -> {len(df)} records")
        return df
    
    def _filter_by_date_range(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter by configured date range"""
        initial_count = len(df)
        
        # Use document_date as primary date field
        df = df.dropna(subset=['document_date']).copy()
        
        if config.START_DATE:
            start_date = pd.to_datetime(config.START_DATE, utc=True)
            df = df[df['document_date'] >= start_date].copy()
        
        if config.END_DATE:
            end_date = pd.to_datetime(config.END_DATE, utc=True)
            df = df[df['document_date'] <= end_date].copy()
        
        logger.info(f"Date filter: {initial_count} -> {len(df)} records")
        return df
    
    def _clean_location_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean address and coordinate data"""
        # Standardize street address
        df['street_address_clean'] = df['street_address'].str.upper().str.strip()
        
        # Validate coordinates (Philadelphia bounds approximately)
        df.loc[
            (df['lat'] < 39.85) | (df['lat'] > 40.15) |
            (df['lng'] < -75.35) | (df['lng'] > -74.95),
            ['lat', 'lng']
        ] = np.nan
        
        return df
    
    def _add_derived_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add useful derived fields"""
        # Extract date components
        df['sale_year'] = df['document_date'].dt.year
        df['sale_month'] = df['document_date'].dt.month
        df['sale_quarter'] = df['document_date'].dt.quarter
        df['sale_year_month'] = df['document_date'].dt.to_period('M')
        df['sale_year_quarter'] = df['document_date'].dt.to_period('Q')
        
        # Calculate days since recording
        df['days_to_record'] = (df['recording_date'] - df['document_date']).dt.days
        
        # Property type inference (basic)
        df['property_type'] = 'Unknown'
        df.loc[df['street_address_clean'].str.contains('UNIT|APT|#', na=False), 'property_type'] = 'Condo/Apartment'
        df.loc[df['condo_name'].notna(), 'property_type'] = 'Condo/Apartment'
        
        # Price per square foot (if assessment data available)
        if 'assessed_value' in df.columns:
            df['price_to_assessment_ratio'] = df['sale_price'] / df['assessed_value'].replace(0, np.nan)
        
        return df
    
    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate records"""
        initial_count = len(df)
        
        # Define columns that should be unique for a transaction
        duplicate_cols = ['street_address', 'document_date', 'sale_price', 'grantees']
        
        df_dedup = df.drop_duplicates(subset=duplicate_cols, keep='first')
        
        logger.info(f"Duplicate removal: {initial_count} -> {len(df_dedup)} records")
        return df_dedup
    
    def aggregate_price_trends(self, df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
        """
        Create aggregated price trend data
        
        Args:
            df: Cleaned DataFrame
            
        Returns:
            Dict of aggregated DataFrames by time period
        """
        aggregations = {}
        
        for period in config.AGGREGATION_PERIODS:
            if period == 'monthly':
                group_col = 'sale_year_month'
            elif period == 'quarterly':
                group_col = 'sale_year_quarter'
            elif period == 'yearly':
                group_col = 'sale_year'
            else:
                continue
            
            agg_data = df.groupby([group_col, 'zip_code']).agg({
                'sale_price': ['count', 'median', 'mean', 'std'],
                'likely_arms_length': 'sum',
                'lat': 'mean',
                'lng': 'mean'
            }).round(2)
            
            # Flatten column names
            agg_data.columns = ['_'.join(col).strip() for col in agg_data.columns.values]
            agg_data = agg_data.reset_index()
            
            # Convert Period index to string for compatibility
            if group_col in agg_data.columns:
                agg_data[group_col] = agg_data[group_col].astype(str)
            
            # Calculate additional metrics
            agg_data['price_percentile_25'] = df.groupby([group_col, 'zip_code'])['sale_price'].quantile(0.25).values
            agg_data['price_percentile_75'] = df.groupby([group_col, 'zip_code'])['sale_price'].quantile(0.75).values
            
            aggregations[period] = agg_data
        
        return aggregations
    
    def get_summary_stats(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Generate summary statistics for transformed data"""
        return {
            'total_sales': len(df),
            'date_range': {
                'start': df['document_date'].min().strftime('%Y-%m-%d'),
                'end': df['document_date'].max().strftime('%Y-%m-%d')
            },
            'price_stats': {
                'median': df['sale_price'].median(),
                'mean': df['sale_price'].mean(),
                'std': df['sale_price'].std(),
                'min': df['sale_price'].min(),
                'max': df['sale_price'].max()
            },
            'zip_code_distribution': df['zip_code'].value_counts().to_dict(),
            'yearly_sales_count': df['sale_year'].value_counts().sort_index().to_dict(),
            'arms_length_percentage': (df['likely_arms_length'].sum() / len(df) * 100).round(2)
        }