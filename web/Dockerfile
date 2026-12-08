# REZI Web Pro / Luxury 360 — application statique servie sous /pro/
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG VITE_TUILES_URL=""
ENV VITE_TUILES_URL=$VITE_TUILES_URL
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html/pro
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
