# Multi-stage build for AURA Audiobooks frontend.
# Stage 1: build static assets with Vite.
# Stage 2: serve with nginx.

# --- Build stage ---
# Node 22 pour rester aligné sur la CI et sur l'engine requis par le lockfile
# (^20.19 || ^22.12 || >=24). Version mineure épinglée pour des builds reproductibles.
FROM node:22.19-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# --- Serve stage ---
FROM nginx:1.27-alpine AS serve
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]