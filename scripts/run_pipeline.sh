#!/usr/bin/env bash
# Run the Lakeflow pipeline from CI, allowing for its own automatic retry.
#
# When an update fails, the pipeline may start a new attempt by itself, and a second
# `bundle run` is then refused ("An active update ... already exists", 9 Dec). So after a
# failure we wait for the pipeline to go idle: if its latest update completed, we're done;
# otherwise we run it again, up to MAX_ATTEMPTS runs in all.
set -uo pipefail

TARGET="${1:-workshop}"
MAX_ATTEMPTS=3
WAIT_POLLS=60     # x 30 s = up to 30 minutes per wait

pipeline_id() {
  databricks bundle summary -t "$TARGET" -o json |
    python3 -c "import json,sys; print(json.load(sys.stdin)['resources']['pipelines']['larkmoor_pipeline']['id'])"
}

# Prints "<pipeline state> <latest update state>", e.g. "IDLE COMPLETED".
pipeline_status() {
  databricks pipelines get "$1" -o json |
    python3 -c "import json,sys; d=json.load(sys.stdin); u=(d.get('latest_updates') or [{}])[0]; print(d.get('state','?'), u.get('state','?'))"
}

for attempt in $(seq 1 "$MAX_ATTEMPTS"); do
  echo "Pipeline run, attempt $attempt of $MAX_ATTEMPTS."
  if databricks bundle run larkmoor_pipeline -t "$TARGET"; then
    exit 0
  fi
  id="$(pipeline_id)"
  echo "Pipeline update failed; waiting for pipeline $id to finish any automatic retry."
  for _ in $(seq 1 "$WAIT_POLLS"); do
    read -r state latest <<<"$(pipeline_status "$id")"
    [ "$state" = "IDLE" ] && break
    sleep 30
  done
  echo "Pipeline is $state; latest update $latest."
  if [ "$state" = "IDLE" ] && [ "$latest" = "COMPLETED" ]; then
    echo "The pipeline's own retry completed."
    exit 0
  fi
done
echo "Pipeline still failing after $MAX_ATTEMPTS attempts." >&2
exit 1
