#!/usr/bin/env bash
# ZIPの中身、破損検査、置換処理はWindows版と共通。
set -euo pipefail
cd "$(dirname "$0")/.."
exec "${PYTHON:-python3}" devel/package.py "$@"
