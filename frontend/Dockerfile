# syntax=docker/dockerfile:1

# Stage 1: build the static files.
FROM node:24.24.0-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY . .
# The API base URL is empty on purpose: the browser calls /api on the same
# origin and nginx forwards it to the backend (see nginx.conf).
RUN npm run build

# Stage 2: serve them with nginx. The "unprivileged" image runs as a
# non-root user (uid 101) and listens on 8080.
FROM nginxinc/nginx-unprivileged:1.29.8-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD wget -qO /dev/null http://127.0.0.1:8080/ || exit 1
