#!/bin/sh
set -eu
# As imagens atuais isolam o SDK no ambiente virtual do LocalStack.
if [ -x /opt/code/localstack/.venv/bin/python ]; then
  exec /opt/code/localstack/.venv/bin/python /scripts/init.py
fi
exec python /scripts/init.py
