FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

RUN apt-get update \
    && apt-get install --yes --no-install-recommends bash curl git jq shellcheck \
    && rm -rf /var/lib/apt/lists/*
