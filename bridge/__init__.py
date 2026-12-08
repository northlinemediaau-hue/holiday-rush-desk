"""Layer 2 glue: the part that talks to the product. Python, runs inside IRIS (Embedded Python) or in
tests with a memory backend. The product's own module ("iris") is imported lazily, only in iris_backend.py."""
