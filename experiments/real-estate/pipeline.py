"""
Main ETL Pipeline for Philadelphia Real Estate Analysis
"""

import logging
import sys
from pathlib import Path
from datetime import datetime
import pandas as pd

# Add project root to path
sys.path.append(str(Path(__file__).parent))

from etl.extract import DataExtractor
from etl.transform import DataTransformer
from etl.load import DataLoader
import config

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('pipeline.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

class RealEstatePipeline:
    """Main ETL Pipeline orchestrator"""
    
    def __init__(self):
        self.extractor = DataExtractor()
        self.transformer = DataTransformer()
        self.loader = DataLoader()
    
    def run_full_pipeline(self, source='csv'):
        """
        Run the complete ETL pipeline
        
        Args:
            source: Data source ('csv' or 'api')
        """
        start_time = datetime.now()
        logger.info("Starting Philadelphia Real Estate ETL Pipeline")
        
        try:
            # EXTRACT
            logger.info("=" * 50)
            logger.info("STEP 1: DATA EXTRACTION")
            logger.info("=" * 50)
            
            if source == 'csv':
                raw_data = self.extractor.extract_from_csv()
            elif source == 'api':
                raw_data = self.extractor.extract_from_api()
            else:
                raise ValueError(f"Invalid source: {source}")
            
            # Get extraction summary
            extraction_summary = self.extractor.get_data_summary(raw_data)
            logger.info(f"Extracted data summary: {extraction_summary}")
            
            # TRANSFORM
            logger.info("=" * 50)
            logger.info("STEP 2: DATA TRANSFORMATION")
            logger.info("=" * 50)
            
            # Clean and filter data
            cleaned_data = self.transformer.clean_and_filter(raw_data)
            
            # Create aggregations
            aggregations = self.transformer.aggregate_price_trends(cleaned_data)
            
            # Get transformation summary
            transform_summary = self.transformer.get_summary_stats(cleaned_data)
            logger.info(f"Transformation summary: {transform_summary}")
            
            # LOAD
            logger.info("=" * 50)
            logger.info("STEP 3: DATA LOADING")
            logger.info("=" * 50)
            
            # Load to SQLite database
            self.loader.load_to_sqlite(cleaned_data, aggregations)
            
            # Load to CSV files
            self.loader.load_to_csv(cleaned_data, aggregations)
            
            # Create dashboard-ready data
            self.loader.create_dashboard_data(cleaned_data, aggregations)
            
            # Export for visualization tools
            self.loader.export_for_visualization(cleaned_data)
            
            # Save summary report
            self.loader.save_summary_report(transform_summary)
            
            # Pipeline completion
            end_time = datetime.now()
            duration = end_time - start_time
            
            logger.info("=" * 50)
            logger.info("PIPELINE COMPLETED SUCCESSFULLY")
            logger.info("=" * 50)
            logger.info(f"Total runtime: {duration}")
            logger.info(f"Records processed: {len(cleaned_data):,}")
            logger.info(f"Output location: {config.OUTPUT_DIR}")
            
            return {
                'success': True,
                'runtime': duration,
                'records_processed': len(cleaned_data),
                'output_files': self._get_output_files(),
                'summary': transform_summary
            }
            
        except Exception as e:
            logger.error(f"Pipeline failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'runtime': datetime.now() - start_time
            }
    
    def run_incremental_update(self):
        """
        Run incremental update using API data
        """
        logger.info("Running incremental data update")
        
        try:
            # Get recent data from API
            new_data = self.extractor.extract_from_api(limit=5000)
            
            if new_data.empty:
                logger.info("No new data available")
                return {'success': True, 'new_records': 0}
            
            # Transform new data
            cleaned_new_data = self.transformer.clean_and_filter(new_data)
            
            if cleaned_new_data.empty:
                logger.info("No new qualifying records after filtering")
                return {'success': True, 'new_records': 0}
            
            # Append to existing database
            import sqlite3
            with sqlite3.connect(config.DATABASE_PATH) as conn:
                cleaned_new_data.to_sql(
                    'real_estate_sales', 
                    conn, 
                    if_exists='append', 
                    index=False
                )
            
            logger.info(f"Added {len(cleaned_new_data)} new records")
            
            return {
                'success': True,
                'new_records': len(cleaned_new_data)
            }
            
        except Exception as e:
            logger.error(f"Incremental update failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _get_output_files(self):
        """Get list of generated output files"""
        output_dir = Path(config.OUTPUT_DIR)
        if output_dir.exists():
            return [str(f) for f in output_dir.iterdir() if f.is_file()]
        return []
    
    def get_pipeline_status(self):
        """Check pipeline status and output files"""
        output_dir = Path(config.OUTPUT_DIR)
        db_path = Path(config.DATABASE_PATH)
        
        status = {
            'output_directory_exists': output_dir.exists(),
            'database_exists': db_path.exists(),
            'output_files': self._get_output_files() if output_dir.exists() else [],
            'last_run': None
        }
        
        # Check for log file to determine last run
        log_file = Path('pipeline.log')
        if log_file.exists():
            status['last_run'] = datetime.fromtimestamp(log_file.stat().st_mtime).isoformat()
        
        return status

def main():
    """Main entry point for the pipeline"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Philadelphia Real Estate ETL Pipeline')
    parser.add_argument('--source', choices=['csv', 'api'], default='csv', 
                       help='Data source to use')
    parser.add_argument('--incremental', action='store_true',
                       help='Run incremental update instead of full pipeline')
    parser.add_argument('--status', action='store_true',
                       help='Check pipeline status')
    
    args = parser.parse_args()
    
    pipeline = RealEstatePipeline()
    
    if args.status:
        status = pipeline.get_pipeline_status()
        print("Pipeline Status:")
        for key, value in status.items():
            print(f"  {key}: {value}")
    elif args.incremental:
        result = pipeline.run_incremental_update()
        print(f"Incremental update result: {result}")
    else:
        result = pipeline.run_full_pipeline(source=args.source)
        print(f"Pipeline result: {result}")

if __name__ == "__main__":
    main()