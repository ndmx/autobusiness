import unittest
from datetime import datetime, timedelta, timezone

import pandas as pd

from etl.transform import DataTransformer


class TransformFilterTests(unittest.TestCase):
    def test_drops_bad_zips_zero_prices_and_future_dates(self):
        future = datetime.now(timezone.utc) + timedelta(days=400)
        frame = pd.DataFrame([
            {
                "zip_code": "00000",
                "document_type": "DEED",
                "total_consideration": 250000,
                "document_date": "2024-06-01",
                "street_address": "1 Bad Zip",
                "grantees": "A",
                "grantors": "B",
                "lat": 39.95,
                "lng": -75.17,
                "recording_date": "2024-06-02",
                "condo_name": None,
            },
            {
                "zip_code": "19146.0",
                "document_type": "DEED",
                "total_consideration": 0,
                "document_date": "2024-06-01",
                "street_address": "2 Zero Price",
                "grantees": "A",
                "grantors": "B",
                "lat": 39.95,
                "lng": -75.17,
                "recording_date": "2024-06-02",
                "condo_name": None,
            },
            {
                "zip_code": "19146-1234",
                "document_type": "DEED",
                "total_consideration": 320000,
                "document_date": future.isoformat(),
                "street_address": "3 Future",
                "grantees": "A",
                "grantors": "B",
                "lat": 39.95,
                "lng": -75.17,
                "recording_date": future.isoformat(),
                "condo_name": None,
            },
            {
                "zip_code": "19146",
                "document_type": "DEED",
                "total_consideration": 341234,
                "document_date": "2024-06-01",
                "street_address": "4 Kept",
                "grantees": "Ada",
                "grantors": "Ben",
                "lat": 39.95,
                "lng": -75.17,
                "recording_date": "2024-06-02",
                "condo_name": None,
            },
            {
                "zip_code": "19147",
                "document_type": "DEED",
                "total_consideration": 100000,
                "document_date": "2024-07-01",
                "street_address": "5 Round",
                "grantees": "LLC One",
                "grantors": "Trust Two",
                "lat": 39.94,
                "lng": -75.15,
                "recording_date": "2024-07-02",
                "condo_name": None,
            },
        ])
        frame["document_date"] = pd.to_datetime(frame["document_date"], utc=True, format="mixed")
        frame["recording_date"] = pd.to_datetime(frame["recording_date"], utc=True, format="mixed")

        cleaned = DataTransformer().clean_and_filter(frame)

        self.assertEqual(list(cleaned["street_address"]), ["4 Kept", "5 Round"])
        summary = DataTransformer().get_summary_stats(cleaned)
        self.assertEqual(summary["arms_length_sales"], 1)
        self.assertEqual(summary["other_sales"], 1)
        charts = DataTransformer().aggregate_price_trends(cleaned)
        chart_rows = charts["monthly"]
        self.assertTrue((chart_rows["zip_code"] == "19146").any())
        self.assertFalse((chart_rows["zip_code"] == "19147").any())


if __name__ == "__main__":
    unittest.main()
