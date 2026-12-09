#!/bin/sh
# headersHelper for Claude Code (.mcp.json): prints the Authorization header for the Larkmoor MCP
# server app, using a fresh OAuth token from the Databricks CLI. Claude Code runs this on every
# connection and again after a 401/403, so the 1-hour token never goes stale and no token is
# stored in the repo. Only the JSON object may go to stdout.
#
# Needs: the Databricks CLI logged in to the workshop workspace
#   (databricks auth login --host <workspace-url> --profile larkmoor).
# The profile defaults to "larkmoor"; set LARKMOOR_DATABRICKS_PROFILE to use another.
databricks auth token -p "${LARKMOOR_DATABRICKS_PROFILE:-larkmoor}" 2>/dev/null | python3 -c '
import json, sys
text = sys.stdin.read()
token = json.loads(text[text.index("{"):])["access_token"]  # skip any CLI notice before the JSON
print(json.dumps({"Authorization": "Bearer " + token}))
'
