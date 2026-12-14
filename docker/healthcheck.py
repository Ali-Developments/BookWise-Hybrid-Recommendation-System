"""Container health probe for the BookWise backend.

Exits 0 only when the real FastAPI readiness endpoint reports HTTP 200, which
happens after the serving snapshot and recommendation models have been fitted.
While models are still loading (roughly 90 seconds) ``/health/ready`` answers
503, so this probe fails and the container stays ``starting`` instead of being
reported as healthy too early.
"""

import sys
import urllib.request

READY_URL = "http://127.0.0.1:8000/health/ready"

try:
    with urllib.request.urlopen(READY_URL, timeout=4) as response:
        sys.exit(0 if response.status == 200 else 1)
except Exception:  # connection refused, 503 while loading, timeout
    sys.exit(1)
