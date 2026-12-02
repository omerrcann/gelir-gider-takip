"""Entry point for the public demo on Streamlit Community Cloud.

Same app as app.py, but in demo mode: each visitor gets a private in-memory
database filled with sample data. Locally, use `streamlit run app.py` instead.
"""

import os
import runpy
from pathlib import Path

os.environ["FINANCE_DEMO"] = "1"
runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")
