"""Process-level set-up: load native libraries once, and share one pool of I/O threads.

On Windows, loading a large native library for the first time while other threads are being
created can leave the process waiting on the loader lock indefinitely. Two measures avoid it:
every heavy library is imported here, on the main thread, before the first request is served;
and concurrent downloads use one long-lived pool instead of creating threads per call.
"""
from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor

POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="berth-io")
_done = False


def preload() -> None:
    """Import the numerical stack and exercise the parquet reader once. Idempotent."""
    global _done
    if _done:
        return
    import numpy as np
    import pandas as pd
    import pyarrow  # noqa: F401
    import pyarrow.parquet  # noqa: F401
    import scipy.optimize  # noqa: F401
    import scipy.sparse  # noqa: F401
    import scipy.sparse.linalg  # noqa: F401
    import scipy.stats  # noqa: F401
    import sklearn.covariance  # noqa: F401
    import sklearn.linear_model  # noqa: F401
    import statsmodels.api  # noqa: F401
    import statsmodels.tsa.api  # noqa: F401
    import statsmodels.tsa.regime_switching.markov_regression  # noqa: F401
    import linearmodels.panel  # noqa: F401

    buf = io.BytesIO()
    pd.DataFrame({"x": np.arange(3.0)}).to_parquet(buf)
    buf.seek(0)
    pd.read_parquet(buf)
    list(POOL.map(lambda i: i, range(8)))  # start the pool's threads now
    _done = True


def keep_worker_threads() -> None:
    """Keep request worker threads alive between requests instead of letting them expire after ten seconds."""
    try:
        from anyio._backends._asyncio import WorkerThread
        WorkerThread.MAX_IDLE_TIME = 3600
    except Exception:
        pass
