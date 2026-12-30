# Template Pack D — Dockerfiles, SPA Nginx, Multi-Env Compose & Host SSL Reverse Proxy

Drop these infrastructure files directly into any new ERP repository to get reproducible `dev`, `beta`, and `prod` deployments with persistent uploads, PostgreSQL 17, and same-origin `/api/` reverse proxying.

---

## 1. `backend/Dockerfile` (`python:3.14-slim`)

```dockerfile
FROM python:3.14-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## 2. `frontend/Dockerfile` & `frontend/nginx.conf`

```dockerfile
# frontend/Dockerfile
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

```nginx
# frontend/nginx.conf — SPA React Router fallback + static asset caching
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    client_max_body_size 25M;

    location / {
        try_files $uri $uri/ /index.html;
    }

    # Optional internal Docker bridge proxy so hitting the frontend container port directly also routes /api/
    location /api/ {
        proxy_pass http://erp_backend_beta:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff2?|ttf|wasm|tflite|task)$ {
        expires 30d;
        add_header Cache-Control "public, immutable";
    }
}
```

---

## 3. `docker-compose.beta.yml` (Localhost-Bound Multi-Service Pattern)

Binding backend and Postgres ports to `127.0.0.1` lets multiple ERP environments (`dev`, `beta`, `prod`, or sister ERPs like Hostel/Purchase) coexist safely on one VM behind host Nginx:

```yaml
name: erp_beta

services:
  backend_beta:
    build:
      context: ./backend
      dockerfile: Dockerfile
    container_name: erp_backend_beta
    restart: always
    env_file:
      - ./backend/.env.beta
    ports:
      - "127.0.0.1:8004:8000"
    environment:
      - ENVIRONMENT=beta
      - PORT=8000
      - UPLOAD_DIR=/app/uploads
    volumes:
      - erp_beta_uploads:/app/uploads
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/health"]
      interval: 10s
      timeout: 5s
      retries: 3
    networks:
      - erp_beta_network

  frontend_beta:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    container_name: erp_frontend_beta
    restart: always
    ports:
      - "127.0.0.1:8003:80"
    depends_on:
      - backend_beta
    networks:
      - erp_beta_network

  db_beta:
    image: postgres:17-alpine
    container_name: erp_db_beta
    restart: always
    environment:
      POSTGRES_USER: erp_user
      POSTGRES_PASSWORD: erp_change_me
      POSTGRES_DB: erp_beta
    ports:
      - "127.0.0.1:5434:5432"
    volumes:
      - erp_beta_postgres_data:/var/lib/postgresql/data
    networks:
      - erp_beta_network

networks:
  erp_beta_network:
    driver: bridge

volumes:
  erp_beta_postgres_data:
  erp_beta_uploads:
```

---

## 4. Host Nginx Reverse Proxy (`HTTP` + `TLS 1.3`)

```nginx
server {
    listen 80;
    server_name beta.yourdomain.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name beta.yourdomain.com;

    client_max_body_size 25M;

    ssl_certificate /etc/letsencrypt/live/beta.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/beta.yourdomain.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    location / {
        proxy_pass http://127.0.0.1:8003;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8004;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## 5. Dev Hot-Reload Rules (`vite.config.ts`, `mobile/nginx.conf` & `dev_proxy.py`)

- **Windows/WSL2 Docker Vite HMR (`frontend/vite.config.ts`):** Mount `./frontend:/app` + anonymous `/app/node_modules` volume and set `server.watch = { usePolling: true, ignored: ['**/playwright-report/**', '**/test-results/**'] }` so Playwright runs never trigger Vite HMR reload storms.
- **Flutter Web Service-Worker Anti-Cache (`mobile/nginx.conf`):** Serve `./mobile/build/web` with `add_header Cache-Control "no-store, no-cache, must-revalidate, proxy-revalidate, max-age=0"; expires off; etag off;` so `flutter_service_worker.js` never caches stale builds.
- **Zero-Dep Local Reverse Proxy (`dev_proxy.py`):** When testing Flutter Web locally against a remote HTTPS API without CORS failures: (1) answer `OPTIONS` preflight directly (`200 OK` echoing `Origin`), (2) strip hop-by-hop & upstream `access-control-*` / `content-encoding` headers, (3) send a standard Chrome `User-Agent` to pass upstream WAFs, and (4) gunzip/inflate bodies on **both `2xx` responses and `urllib.error.HTTPError` (`4xx`/`5xx`)** so FastAPI JSON validation errors pass through intact!
