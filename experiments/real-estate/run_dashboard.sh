#!/bin/bash
# Philadelphia Real Estate Dashboard Launcher
set -euo pipefail
cd "$(dirname "$0")"

if [[ -x .venv/bin/python ]]; then
    python_bin=.venv/bin/python
elif [[ -x venv/bin/python ]]; then
    python_bin=venv/bin/python
else
    echo "Set up this experiment's environment first:"
    echo "  cd \"$(pwd)\""
    echo "  uv venv --python 3.12"
    echo "  uv pip install --python .venv/bin/python -r requirements.txt"
    exit 1
fi

echo "🏠 Starting Philadelphia Real Estate Dashboard..."
echo "=================================="

# Check if data exists
if [ ! -f "output/philly_real_estate.db" ]; then
    echo "⚠️  Database not found. Running ETL pipeline first..."
    "$python_bin" pipeline.py --source csv
    echo "✅ ETL pipeline completed"
fi

# Launch dashboard
echo "🚀 Launching Streamlit dashboard..."
echo "Dashboard will open at: http://localhost:8501"
echo "Press Ctrl+C to stop the dashboard"
echo "=================================="

exec "$python_bin" -m streamlit run dashboard.py
