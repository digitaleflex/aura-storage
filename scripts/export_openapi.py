#!/usr/bin/env python3
"""Export the OpenAPI schema from the AURA API without running a server."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import api.main as main_module
app = main_module.app
schema = app.openapi()

output = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "openapi.json")
os.makedirs(os.path.dirname(output), exist_ok=True)
with open(output, "w") as f:
    json.dump(schema, f, indent=2)
print(f"Exported OpenAPI schema to {output} ({len(schema.get('paths', {}))} paths)")