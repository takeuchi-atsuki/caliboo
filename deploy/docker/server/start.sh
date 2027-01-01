#!/bin/sh
set -eu

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  # 公式イメージの初期化だけで使う一時値。初回 SQL で postgres のパスワードは無効になる。
  nonce="$(od -An -N48 -tx1 /dev/urandom | tr -d ' \n')"
  test "${#nonce}" -eq 96
  export POSTGRES_PASSWORD="$nonce"
  unset nonce
fi

set -- postgres -c password_encryption=scram-sha-256
case "${CALIBOO_SERVER_TLS:-false}" in
  false) set -- "$@" -c hba_file=/opt/caliboo/pg_hba.conf -c listen_addresses= ;;
  true)
    # Docker Desktop の bind mount では秘密鍵の権限を保証できないため tmpfs 内で整える。
    (
      umask 077
      cp /run/secrets/server.crt /run/caliboo-tls/server.crt
      cp /run/secrets/server.key /run/caliboo-tls/server.key
      chown postgres:postgres /run/caliboo-tls/server.crt /run/caliboo-tls/server.key
      chmod 600 /run/caliboo-tls/server.key
    )
    set -- "$@" -c hba_file=/opt/caliboo/pg_hba-tls.conf \
      -c 'listen_addresses=*' -c ssl=on -c ssl_min_protocol_version=TLSv1.2 \
      -c ssl_cert_file=/run/caliboo-tls/server.crt -c ssl_key_file=/run/caliboo-tls/server.key
    ;;
  *) echo "Invalid CALIBOO_SERVER_TLS" >&2; exit 1 ;;
esac
exec docker-entrypoint.sh "$@"
