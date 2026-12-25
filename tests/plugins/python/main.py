"""A plugin with a second module: running it writes a __pycache__ folder."""
import json
import sys

import greeting

if sys.argv[-1] == "spec":
    print(json.dumps({
        "protocol_version": 1, "name": "test-python", "version": "1.0.0",
        "node_types": [{"type": "source_test_python", "kind": "source", "display_name": greeting.NAME}],
    }))
