FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS client
WORKDIR /build
COPY web/package*.json ./
RUN --mount=type=secret,id=ca NODE_EXTRA_CA_CERTS=/run/secrets/ca npm ci
COPY web/ .
RUN npm run build

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
WORKDIR /srv
COPY requirements.txt .
RUN --mount=type=secret,id=ca PIP_CERT=/run/secrets/ca pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements.txt
COPY --from=client --chown=10001:10001 /build/dist web/dist
COPY --chown=10001:10001 api api
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
CMD ["uvicorn","api.main:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
