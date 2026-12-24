#!/usr/bin/env bash
# Validate, test, then deploy to Cloud Run. Set PROJECT and REGION in the environment if needed.
set -euo pipefail
cd "$(dirname "$0")"
REGION="${REGION:-europe-west1}"
uv run python -m recycling.tools.validate
uv run pytest -q
gcloud run deploy recycling \
  ${PROJECT:+--project "$PROJECT"} \
  --source . \
  --region "$REGION" \
  --max-instances 1 \
  --min-instances 0 \
  --allow-unauthenticated
