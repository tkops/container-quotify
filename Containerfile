FROM docker-remote-public-dockerhub.artifactory.roseninspection.net/library/python:3.12-slim

# Arbeitsverzeichnis
ARG TAG=v25.9.3
WORKDIR /app

# Systemabhängigkeiten (z. B. für pip-Builds)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Requirements zuerst kopieren, damit Layer gecached werden
COPY ./src/requirements.txt .
COPY src/pip.conf /etc/pip.conf

RUN pip install --no-cache-dir -r requirements.txt

# App-Code kopieren
COPY ./src/ .

# Flask braucht, dass app.py vorhanden ist
ENV FLASK_APP=app.py
ENV PORT=8080
ENV PYTHONUNBUFFERED=1

# Standard: TLS wird von OpenShift-Route/Ingress terminiert
CMD ["python", "app.py"]

