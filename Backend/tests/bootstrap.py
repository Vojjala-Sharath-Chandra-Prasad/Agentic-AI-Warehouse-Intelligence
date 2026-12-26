"""Select isolated credentials before importing the application or its engine."""

import os
import sys

if "app.config" in sys.modules and os.environ.get("WAREHOUSE_TEST_MODE") != "1":
    raise RuntimeError("Start the test suite in a fresh process before loading FastAPI.")

os.environ["WAREHOUSE_TEST_MODE"] = "1"
