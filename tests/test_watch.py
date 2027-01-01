"""Azure's monitoring is only switched on there, so make sure here that it can start."""

import os
import subprocess
import sys

NOWHERE = (
    "InstrumentationKey=00000000-0000-0000-0000-000000000000;IngestionEndpoint=http://127.0.0.1:9/"
)


def test_monitoring_starts():
    began = "from regs import watch; watch.start(); watch.count('test'); import os; os._exit(0)"
    env = os.environ | {"APPLICATIONINSIGHTS_CONNECTION_STRING": NOWHERE}
    done = subprocess.run([sys.executable, "-c", began], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
