FROM python:3.12-slim

WORKDIR /app

# Install Node.js 20 + npm + build essentials
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    gnupg \
    && mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_20.x nodistro main" > /etc/apt/sources.list.d/nodesource.list \
    && apt-get update && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Build React frontend
COPY frontend/package*.json ./frontend/
RUN cd frontend && npm ci --no-audit --no-fund
COPY frontend/ ./frontend/
RUN cd frontend && npm run build

# Install Python backend into backend/venv (expected by server.js)
COPY backend/requirements.txt ./backend/
RUN python3 -m venv /app/backend/venv \
    && /app/backend/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /app/backend/venv/bin/pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy backend and Node.js gateway
COPY backend/ ./backend/
COPY package.json server.js ./

ENV PORT=7860
ENV EMBEDDING_DEVICE=cpu

EXPOSE 7860

CMD ["npm", "start"]
