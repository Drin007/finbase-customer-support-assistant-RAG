/**
 * Node.js Production Gateway & Dev Orchestrator
 * - Spawns the Python FastAPI + LangChain RAG backend on port 8000 (or BACKEND_PORT)
 * - In production mode: serves the built React frontend (frontend/dist) and proxies /api/* to FastAPI
 * - In --dev mode: launches Vite HMR dev server alongside FastAPI
 */
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');

const ROOT = __dirname;
const BACKEND_DIR = path.join(ROOT, 'backend');
const FRONTEND_DIR = path.join(ROOT, 'frontend');
const DIST_DIR = path.join(FRONTEND_DIR, 'dist');
const IS_DEV = process.argv.includes('--dev');
const PORT = Number(process.env.PORT || 3000);
const BACKEND_PORT = Number(process.env.BACKEND_PORT || 8000);

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.ico': 'image/x-icon',
};

const pythonBin = process.platform === 'win32'
  ? path.join(BACKEND_DIR, 'venv', 'Scripts', 'python.exe')
  : path.join(BACKEND_DIR, 'venv', 'bin', 'python');

const backendProc = spawn(
  pythonBin,
  ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(BACKEND_PORT)],
  { cwd: BACKEND_DIR, stdio: 'inherit' }
);

let viteProc = null;
if (IS_DEV) {
  viteProc = spawn('npm', ['run', 'dev'], {
    cwd: FRONTEND_DIR,
    stdio: 'inherit',
    shell: process.platform === 'win32',
  });
} else {
  const server = http.createServer((req, res) => {
    const reqUrl = req.url || '/';
    if (reqUrl.startsWith('/api') || reqUrl.startsWith('/docs') || reqUrl.startsWith('/openapi.json')) {
      const proxyReq = http.request(
        {
          hostname: '127.0.0.1',
          port: BACKEND_PORT,
          path: reqUrl,
          method: req.method,
          headers: req.headers,
        },
        (proxyRes) => {
          res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
          proxyRes.pipe(res, { end: true });
        }
      );
      proxyReq.on('error', (err) => {
        res.writeHead(502, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ detail: `Backend unavailable: ${err.message}` }));
      });
      req.pipe(proxyReq, { end: true });
      return;
    }

    const cleanPath = reqUrl.split('?')[0];
    let filePath = path.join(DIST_DIR, cleanPath === '/' ? 'index.html' : cleanPath);
    if (!filePath.startsWith(DIST_DIR) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      filePath = path.join(DIST_DIR, 'index.html');
    }
    if (!fs.existsSync(filePath)) {
      res.writeHead(404, { 'Content-Type': 'text/plain' });
      res.end('Frontend dist not built yet. Run: npm run build:frontend');
      return;
    }
    const ext = path.extname(filePath).toLowerCase();
    const isHashedAsset = cleanPath.startsWith('/assets/');
    res.writeHead(200, {
      'Content-Type': MIME_TYPES[ext] || 'application/octet-stream',
      'Cache-Control': isHashedAsset ? 'public, max-age=31536000, immutable' : 'no-cache',
    });
    fs.createReadStream(filePath).pipe(res);
  });

  server.listen(PORT, () => {
    console.log(`FinBase RAG Studio running on http://127.0.0.1:${PORT} (proxying /api -> :${BACKEND_PORT})`);
  });
}

function shutdown() {
  if (viteProc) viteProc.kill('SIGTERM');
  backendProc.kill('SIGTERM');
  process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
