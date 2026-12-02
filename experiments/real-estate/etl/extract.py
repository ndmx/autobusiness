"""
Data extraction module for Philadelphia Real Estate ETL Pipeline
"""

import pandas as pd
import requests
import logging
from typing import Optional, Dict, Any
from datetime import datetime
import config

logger = logging.getLogger(__name__)

class DataExtractor:
    """Handles data extraction from CSV files and APIs"""
    
    def __init__(self):
        self.csv_path = config.DATA_SOURCE
        self.api_base = config.PHILLY_API_BASE
        
    def extract_from_csv(self) -> pd.DataFrame:
        """
        Extract real estate transfer data from CSV file
        
        Returns:
            pd.DataFrame: Raw real estate transfer data
        """
        try:
            logger.info(f"Reading data from {self.csv_path}")
            
            # Read CSV with explicit data types for better performance
            dtype_dict = {
                'objectid': 'int64',
                'document_id': 'str',
                'document_type': 'str',
                'zip_code': 'str',  # Convert to string after reading
                'ward': 'str',
                'total_consideration': 'float64',
                'cash_consideration': 'float64',
                'assessed_value': 'float64',
                'lat': 'float64',
                'lng': 'float64'
            }
            
            # Read CSV first without parsing dates to handle format issues
            df = pd.read_csv(
                self.csv_path,
                low_memory=False
            )
            
            # Convert ZIP codes to string format and normalize
            df['zip_code'] = df['zip_code'].astype(str).str.zfill(9)  # Pad to 9 digits
            df['zip_code'] = df['zip_code'].str[:5]  # Extract first 5 digits as ZIP
            
            # Parse dates with error handling
            date_columns = ['display_date', 'document_date', 'recording_date']
            for col in date_columns:
                if col in df.columns:
                    df[col] = pd.to_datetime(df[col], errors='coerce')
            
            logger.info(f"Successfully loaded {len(df)} records from CSV")
            return df
            
        except Exception as e:
            logger.error(f"Error reading CSV file: {e}")
            raise
    
    def extract_from_api(self, limit: int = 1000, offset: int = 0) -> pd.DataFrame:
        """
        Extract recent data from Philadelphia Open Data API
        
        Args:
            limit: Number of records to fetch
            offset: Starting offset for pagination
            
        Returns:
            pd.DataFrame: Recent real estate transfer data
        """
        try:
            params = {
                '$limit': limit,
                '$offset': offset,
                '$order': 'deed_date DESC',
                '$where': f"zip_code in ({','.join([f"'{z}'" for z in config.SOUTHEAST_ZIPS])})"
            }
            
            logger.info(f"Fetching data from API: limit={limit}, offset={offset}")
            response = requests.get(self.api_base, params=params, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            df = pd.DataFrame(data)
            
            if not df.empty:
                # Standardize column names to match CSV format
                df = self._standardize_api_columns(df)
                
            logger.info(f"Successfully fetched {len(df)} records from API")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching from API: {e}")
            raise
    
    def _standardize_api_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Standardize API column names to match CSV format
        
        Args:
            df: DataFrame from API
            
        Returns:
            pd.DataFrame: Standardized DataFrame
        """
        # Map API columns to CSV column names
        column_mapping = {
            'deed_date': 'document_date',
            'sale_price': 'total_consideration',
            'parcel_number': 'opa_account_num',
            # Add more mappings as needed
        }
        
        df = df.rename(columns=column_mapping)
        
        # Convert date columns
        date_columns = ['document_date', 'display_date', 'recording_date']
        for col in date_columns:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors='coerce')
        
        return df
    
    def get_data_summary(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Get summary statistics of the extracted data
        
        Args:
            df: DataFrame to analyze
            
        Returns:
            Dict: Summary statistics
        """
        summary = {
            'total_records': len(df),
            'date_range': {
                'start': df['document_date'].min(),
                'end': df['document_date'].max()
            },
            'zip_codes': sorted(df['zip_code'].dropna().unique().tolist()),
            'document_types': df['document_type'].value_counts().to_dict(),
            'missing_coordinates': df[['lat', 'lng']].isnull().sum().sum(),
            'price_range': {
                'min': df['total_consideration'].min(),
                'max': df['total_consideration'].max(),
                'median': df['total_consideration'].median()
            }
        }
        
        return summary