# ----------------------------------------
# Base image
# ----------------------------------------

FROM docker.io/library/python:3.12-slim

COPY --from=node:24-bookworm-slim /usr/local /usr/local

# ----------------------------------------
# TLSハンドシェイク遅延回避設定
# ----------------------------------------

COPY openssl-x25519.cnf /etc/ssl/openssl-x25519.cnf

ENV OPENSSL_CONF=/etc/ssl/openssl-x25519.cnf

# Node.js と PostgreSQL の開発ツール。
RUN apt-get update \
    && apt-get install -y --no-install-recommends ethtool libatomic1 postgresql-client \
    && apt-get clean

# データ分析用の追加依存。アプリとテストは setup.sh で同一のロックファイルから導入する。
COPY requirements.txt /tmp/
RUN --mount=type=cache,target=/root/.cache/pip,id=pip-py312,sharing=locked \
    python3 -m pip install --progress-bar off --upgrade pip \
    && python3 -m pip install --root-user-action=ignore -r /tmp/requirements.txt
