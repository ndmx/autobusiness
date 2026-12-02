"""
Configuration settings for Philadelphia Real Estate ETL Pipeline
"""

# Data source configuration
DATA_SOURCE = "/Users/ndmx0/Downloads/RTT_SUMMARY.csv"
OUTPUT_DIR = "output"
DATABASE_PATH = "output/philly_real_estate.db"

# Southeast Philadelphia ZIP codes
SOUTHEAST_ZIPS = [
    "19145",  # South Philly - Newbold/Point Breeze
    "19146",  # South Philly - Graduate Hospital/Point Breeze  
    "19147",  # South Philly - Bella Vista/Queen Village
    "19148",  # South Philly - Girard Estate/Pennsport
    "19106",  # Old City/Society Hill
    "19103",  # Center City East/Washington Square West
]

# Data filtering criteria
MIN_SALE_PRICE = 100000  # Filter out likely non-arm's length sales
MAX_SALE_PRICE = 5000000  # Filter out outliers
DOCUMENT_TYPES = ["DEED"]  # Only actual sales, not mortgages

# Date range for analysis (None = all available data)
START_DATE = "2014-01-01"  # 10+ years of data
END_DATE = None  # Current date

# Aggregation settings
AGGREGATION_PERIODS = ["monthly", "quarterly", "yearly"]
METRICS_TO_CALCULATE = [
    "median_price",
    "mean_price", 
    "count_sales",
    "price_per_sqft",  # If area data available
    "price_percentiles"
]

# API configuration for live updates (optional)
PHILLY_API_BASE = "https://data.phila.gov/resource/wwvr-x7r4.json"
API_RATE_LIMIT = 50  # requests per minute