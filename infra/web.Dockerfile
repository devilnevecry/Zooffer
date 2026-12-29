FROM node:24-alpine AS build
WORKDIR /src
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM caddy:2-alpine
RUN mkdir -p /data/caddy /config/caddy /srv && chown -R 10001:10001 /data /config /srv
COPY --from=build /src/dist /srv
COPY infra/Caddyfile /etc/caddy/Caddyfile
USER 10001:10001
EXPOSE 80 443 443/udp
