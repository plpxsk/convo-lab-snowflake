"""Show Snowflake credits used in the last 7 days: `make spend`.

ACCOUNT_USAGE views lag by up to a few hours, so recent Cortex calls may be missing.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from convo import db  # noqa: E402

SPEND_SQL = """
    SELECT TO_DATE(start_time) AS day, service_type, ROUND(SUM(credits_used), 3) AS credits
    FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_HISTORY
    WHERE start_time >= DATEADD(day, -7, CURRENT_DATE)
    GROUP BY day, service_type
    HAVING SUM(credits_used) >= 0.001
    ORDER BY day, credits DESC
"""

with db.connect() as conn:
    total = 0
    for day, service, credits in conn.cursor().execute(SPEND_SQL).fetchall():
        total += credits
        print(f"{day}  {service:28} {credits:8.3f}")
    print(f"{'total credits, last 7 days':40} {total:8.3f}")
