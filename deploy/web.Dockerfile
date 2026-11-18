FROM node:22-alpine AS dashboard
WORKDIR /app
COPY apps/dashboard/package*.json ./
RUN npm ci
COPY apps/dashboard ./
RUN npm run build

# Quand apps/terrain existera : décommenter ce stage et la ligne COPY correspondante.
# FROM node:22-alpine AS terrain
# WORKDIR /app
# COPY apps/terrain/package*.json ./
# RUN npm ci
# COPY apps/terrain ./
# RUN npm run build

FROM nginx:1.27-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=dashboard /app/dist /usr/share/nginx/html/dashboard
# COPY --from=terrain /app/dist /usr/share/nginx/html/terrain
