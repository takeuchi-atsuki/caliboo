FROM postgres:18-alpine
RUN mkdir -p /opt/caliboo && chmod 0755 /opt/caliboo
COPY --chmod=0644 server/start.sh server/pg_hba.conf server/pg_hba-tls.conf shared-access.sql /opt/caliboo/
COPY --chmod=0644 server/init.sql /docker-entrypoint-initdb.d/10-caliboo-team.sql
