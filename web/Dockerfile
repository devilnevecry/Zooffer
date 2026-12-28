# syntax=docker/dockerfile:1
# Build from the web directory:
#   docker build -t zooffer/web:latest web
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:22-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ARG NEXT_PUBLIC_APP_URL=http://localhost:3000
ARG NEXT_PUBLIC_TELEGRAM_BOT_USERNAME
ARG NEXT_PUBLIC_TELEGRAM_BOT_URL
ARG NEXT_PUBLIC_TELEGRAM_MINI_APP_URL
ARG NEXT_PUBLIC_TELEGRAM_CHANNEL_URL
ARG NEXT_PUBLIC_ENABLE_ANIMAL_COMMERCIAL_LISTINGS=false
ARG NEXT_PUBLIC_ENABLE_MARKET_ORDERS=false
ARG API_INTERNAL_URL=http://localhost:8000
ENV NEXT_PUBLIC_APP_URL=$NEXT_PUBLIC_APP_URL \
    NEXT_PUBLIC_TELEGRAM_BOT_USERNAME=$NEXT_PUBLIC_TELEGRAM_BOT_USERNAME \
    NEXT_PUBLIC_TELEGRAM_BOT_URL=$NEXT_PUBLIC_TELEGRAM_BOT_URL \
    NEXT_PUBLIC_TELEGRAM_MINI_APP_URL=$NEXT_PUBLIC_TELEGRAM_MINI_APP_URL \
    NEXT_PUBLIC_TELEGRAM_CHANNEL_URL=$NEXT_PUBLIC_TELEGRAM_CHANNEL_URL \
    NEXT_PUBLIC_ENABLE_ANIMAL_COMMERCIAL_LISTINGS=$NEXT_PUBLIC_ENABLE_ANIMAL_COMMERCIAL_LISTINGS \
    NEXT_PUBLIC_ENABLE_MARKET_ORDERS=$NEXT_PUBLIC_ENABLE_MARKET_ORDERS \
    API_INTERNAL_URL=$API_INTERNAL_URL \
    NEXT_TELEMETRY_DISABLED=1
RUN --network=none npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
RUN mkdir -p /app/.next/cache && chown -R node:node /app/.next/cache
USER node
EXPOSE 3000
CMD ["node", "server.js"]
