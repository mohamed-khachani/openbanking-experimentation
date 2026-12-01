#!/bin/bash

cd "$(dirname "$0")"

source .venv/bin/activate

python -m uvicorn server:app \
  --host 127.0.0.1 \
  --port 8000 \
  --ssl-keyfile localhost+1-key.pem \
  --ssl-certfile localhost+1.pem \
  --no-access-log