# Build stage
FROM node:18-alpine as builder

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci

COPY . .

# Build React app
ARG VITE_STREAM_URL=/stream
ENV VITE_STREAM_URL=$VITE_STREAM_URL
ARG VITE_FRAME_URL=/frame.jpg
ENV VITE_FRAME_URL=$VITE_FRAME_URL
RUN npm run build

# Production stage - serve with Nginx
FROM nginx:alpine

# Copy built app to nginx
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy nginx config
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
