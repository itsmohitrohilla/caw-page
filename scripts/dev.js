// The local preview at http://localhost:8787: npm run dev. What people send stays in memory, and emails are only printed.
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { Readable } from 'node:stream';
import { extname, join, normalize } from 'node:path';
import { memoryStore } from '../src/store.memory.js';
import worker from '../src/worker.js';

const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.png': 'image/png', '.jpg': 'image/jpeg', '.woff2': 'font/woff2', '.glb': 'model/gltf-binary', '.json': 'application/json', '.txt': 'text/plain', '.mp4': 'video/mp4' };
const env = { ADMIN_KEY: 'admin', ADMIN_USER: 'caw', ADMIN_PASSWORD: 'caw', ...process.env, store: memoryStore(), mail: async (to, { subject, text }) => console.log(`\nEmail to ${to}: ${subject}\n${text}`) };
const root = new URL('../public/', import.meta.url).pathname;

createServer(async (request, response) => {
  const url = new URL(request.url, 'http://localhost:8787');
  try {
    if (/^\/(api|admin)\//.test(url.pathname)) {
      const body = ['GET', 'HEAD'].includes(request.method) ? undefined : await new Response(Readable.toWeb(request)).arrayBuffer();
      const answer = await worker.fetch(new Request(url, { method: request.method, headers: request.headers, body }), env);
      response.writeHead(answer.status, [...answer.headers].flat());
      response.end(Buffer.from(await answer.arrayBuffer()));
      return;
    }
    const path = normalize(decodeURIComponent(url.pathname));
    const file = await readFile(join(root, path.endsWith('/') ? `${path}index.html` : path));
    response.writeHead(200, { 'Content-Type': TYPES[extname(path)] ?? (path.endsWith('/') ? TYPES['.html'] : 'application/octet-stream'), 'Cache-Control': 'no-cache' });
    response.end(file);
  } catch (error) {
    if (!['ENOENT', 'EISDIR'].includes(error.code)) console.error(error);
    response.writeHead(404).end('Not found');
  }
}).listen(8787, '127.0.0.1', () => console.log('http://localhost:8787'));
