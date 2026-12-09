import { createReadStream } from 'node:fs';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';

const dist = new URL('../../apps/desktop/dist/', import.meta.url);
const contentTypes = {
  html: 'text/html; charset=utf-8',
  js: 'text/javascript',
  css: 'text/css',
};
const server = createServer((request, response) => {
  const path = request.url === '/' ? 'index.html' : request.url?.slice(1);
  if (!path || !/^(?:index\.html|assets\/[\w.-]+)$/.test(path)) {
    response.writeHead(404).end();
    return;
  }
  const stream = createReadStream(new URL(path, dist));
  stream.once('error', () => response.writeHead(404).end());
  stream.once('open', () => {
    response.setHeader('Content-Type', contentTypes[path.split('.').at(-1)] ?? 'application/octet-stream');
    stream.pipe(response);
  });
});

export const config = {
  runner: 'local',
  specs: [fileURLToPath(new URL('./preparation_t011.spec.ts', import.meta.url))],
  framework: 'mocha',
  reporters: ['spec'],
  logLevel: 'warn',
  maxInstances: 1,
  capabilities: [{ browserName: 'chrome', 'goog:chromeOptions': { args: ['--headless'] } }],
  async onPrepare() {
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    process.env.T011_APP_URL = `http://127.0.0.1:${server.address().port}`;
  },
  async onComplete() {
    server.close();
    await once(server, 'close');
  },
};
