# BookWise frontend — multi-stage build: type-check + Vite build, then Nginx.
# Build context is frontend/:  docker build -t bookwise-frontend:12 .

# ---------------------------------------------------------------- stage 1
FROM node:22-alpine AS build
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
# "npm run build" runs the existing TypeScript check first (tsc --noEmit),
# then emits the production bundle into dist/.
RUN npm run build

# ---------------------------------------------------------------- stage 2
FROM nginx:1.27-alpine

# SPA routing plus a same-origin reverse proxy to the backend service.
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
