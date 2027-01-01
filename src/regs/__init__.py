import os

# The library that runs the search models reports usage to Microsoft unless told not to beforehand.
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
