FROM ghcr.io/spiffe/spire-server:1.16.1@sha256:8b10b89e4bde50ffb6ea9c0881e0a9de43d44cbfab597ef438c864801a2bafff AS server
FROM ghcr.io/spiffe/spire-agent:1.16.1@sha256:9b3cc5ecf69dfb4ae942a5910614600d5ec6aff4a86e1eb71662949bf9a80c7a AS agent
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
COPY --from=server /opt/spire/bin/spire-server /usr/local/bin/
COPY --from=agent /opt/spire/bin/spire-agent /usr/local/bin/
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app:/app/tests:/app/lab
ENTRYPOINT ["python3", "-u", "lab/start.py"]
