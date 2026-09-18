import os

# Tiny 384-dimensional dot products do not need a large BLAS worker pool.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
