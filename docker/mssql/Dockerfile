FROM mcr.microsoft.com/mssql/server:2022-latest@sha256:ba4c8329f48fb8f02e1416be6a930ebfd71268caee78aa985f3af4315e457c89
USER root
# Keep the FTS package at exactly the engine version; never upgrade an existing database implicitly.
RUN echo 'deb [arch=amd64] https://packages.microsoft.com/ubuntu/22.04/mssql-server-2022 jammy main' > /etc/apt/sources.list.d/mssql-server.list \
    && apt-get update \
    && version="$(apt-cache madison mssql-server-fts | awk '$3 ~ /^16\.0\.4265\.3-/ {print $3; exit}')" \
    && test -n "$version" \
    && cd /tmp && apt-get download "mssql-server-fts=${version}" \
    && dpkg-deb -x /tmp/mssql-server-fts_*.deb / \
    && rm /tmp/mssql-server-fts_*.deb \
    && rm -rf /var/lib/apt/lists/*
USER mssql
