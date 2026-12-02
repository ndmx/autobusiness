# Philadelphia Real Estate Price Trends ETL Pipeline

This standalone experiment now lives under AutoBiz at `experiments/real-estate/`.
Run commands from this directory. Existing outputs were preserved; the source CSV
is still configured separately in `config.py`. Its dependencies and database are
independent from the business-listing app.

A comprehensive ETL pipeline for analyzing property price trends in Southeast Philadelphia over the past 10+ years.

## Features

- **Extract** data from CSV files and Philadelphia Open Data API
- **Transform** and clean real estate transfer data with intelligent filtering
- **Load** results to SQLite database and dashboard-ready CSV files
- **Aggregate** price trends by month, quarter, and year
- **Geographic filtering** for Southeast Philadelphia ZIP codes (19145, 19146, 19147, 19148, 19106, 19103)
- **Data quality** filtering to identify arm's-length sales transactions

## Project Structure

```
RealEstate Price Trends/
├── etl/
│   ├── __init__.py
│   ├── extract.py      # Data extraction from CSV/API
│   ├── transform.py    # Data cleaning and transformation
│   └── load.py         # Data loading and export
├── output/             # Generated output files (created by pipeline)
├── config.py           # Configuration settings
├── pipeline.py         # Main pipeline orchestrator
├── requirements.txt    # Python dependencies
└── README.md          # This file
```

## Installation

1. Create this experiment's environment and install dependencies:
```bash
uv venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
source .venv/bin/activate
```

2. Update the data source path in `config.py`:
```python
DATA_SOURCE = "/path/to/your/RTT_SUMMARY.csv"
```

## Usage

Launch the dashboard with `bash run_dashboard.sh`. The launcher resolves its own
directory, uses `.venv` (or an existing `venv`), and stops if ETL fails. The
preserved database is used when present; preparing a fresh database requires the
CSV configured in `config.py`.

### Run Full Pipeline

Process the complete dataset:
```bash
python pipeline.py --source csv
```

### Run Incremental Update

Get latest data from API:
```bash
python pipeline.py --source api --incremental
```

### Check Pipeline Status

```bash
python pipeline.py --status
```

## Output Files

The pipeline generates several output files in the `output/` directory:

### Database
- `philly_real_estate.db` - SQLite database with cleaned data and aggregations

### CSV Files
- `cleaned_real_estate_sales.csv` - Main cleaned dataset
- `sales_trends_monthly.csv` - Monthly aggregated trends
- `sales_trends_quarterly.csv` - Quarterly aggregated trends  
- `sales_trends_yearly.csv` - Yearly aggregated trends

### Dashboard Data
- `monthly_price_trends.csv` - Time series data for charts
- `zip_code_summary.csv` - Geographic summary by ZIP code
- `recent_sales.csv` - Latest 100 sales for real-time updates
- `sales_with_coordinates.csv` - Sales data with lat/lng for mapping

### Reports
- `data_summary_report.txt` - Summary statistics and data quality metrics

## Configuration

Key settings in `config.py`:

```python
# Geographic scope
SOUTHEAST_ZIPS = ["19145", "19146", "19147", "19148", "19106", "19103"]

# Price filtering
MIN_SALE_PRICE = 10000   # Filter out non-arm's length sales
MAX_SALE_PRICE = 5000000 # Filter out outliers

# Date range
START_DATE = "2014-01-01"  # 10+ years of data
```

## Data Quality Features

- **Geographic filtering** - Only Southeast Philadelphia ZIP codes
- **Transaction type filtering** - Only actual sales (DEED documents)
- **Price validation** - Remove extreme values and likely non-arm's length sales
- **Duplicate detection** - Remove duplicate transactions
- **Coordinate validation** - Verify lat/lng within Philadelphia bounds
- **Arms-length detection** - Flag likely market-rate transactions

## API Integration

The pipeline supports both batch processing and incremental updates:

- **Batch**: Process historical CSV data (970K+ records)
- **Incremental**: Fetch recent data from Philadelphia Open Data API
- **Rate limiting**: Respects API limits (50 requests/minute)

## Database Schema

### real_estate_sales
Main table with cleaned sales data including:
- Property details (address, ZIP, coordinates)
- Sale information (price, date, parties)
- Derived fields (sale year/month/quarter, property type)
- Data quality flags (arms-length indicator)

### sales_trends_[period]
Aggregated trend tables by period:
- Price statistics (median, mean, count, percentiles)
- Geographic aggregation by ZIP code
- Time-based grouping (monthly/quarterly/yearly)

## Logging

The pipeline logs all operations to:
- `pipeline.log` - File-based logging
- Console output - Real-time progress

## Example Usage

```python
from pipeline import RealEstatePipeline

# Initialize pipeline
pipeline = RealEstatePipeline()

# Run full processing
result = pipeline.run_full_pipeline(source='csv')

# Check results
if result['success']:
    print(f"Processed {result['records_processed']:,} records")
    print(f"Runtime: {result['runtime']}")
else:
    print(f"Pipeline failed: {result['error']}")
```

## Dashboard Integration

Output files are optimized for dashboard tools:

- **Plotly/Dash**: Use `monthly_price_trends.csv` for time series
- **Folium/Leaflet**: Use `sales_with_coordinates.csv` for mapping  
- **Tableau**: Import SQLite database directly
- **Power BI**: Connect to generated CSV files
- **Custom Apps**: Query SQLite database with SQL

## Performance

- **Processing time**: ~2-5 minutes for 970K records
- **Memory usage**: ~1-2GB peak (chunked processing available)
- **Storage**: ~100MB SQLite database + CSV files
- **Incremental updates**: <30 seconds for recent data

---

**Designed by edentv** - Creator Studio
