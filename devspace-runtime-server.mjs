import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [cli, publicBaseUrl, ...allowedRoots] = process.argv.slice(2);
if (!cli || !publicBaseUrl || !allowedRoots.length) {
  throw new Error('缺少 DevSpace CLI 路径、公网地址或授权目录。');
}

const dist = path.resolve(path.dirname(cli), '..', 'dist');
const importDevSpace = name => import(pathToFileURL(path.join(dist, name)).href);
const [{ loadConfig }, { configureHttpServer, createServer }, { shutdownHttpServer }, { pruneStaleManagedWorktrees }] =
  await Promise.all(['config.js', 'server.js', 'server-shutdown.js', 'worktree-prune.js'].map(importDevSpace));

const config = loadConfig();
config.allowedRoots = allowedRoots;
config.publicBaseUrl = publicBaseUrl;
const publicHost = new URL(publicBaseUrl).hostname;
if (!config.allowedHosts.includes(publicHost) && !config.allowedHosts.includes('*')) {
  config.allowedHosts.push(publicHost);
}

try {
  const cleanup = await pruneStaleManagedWorktrees(config);
  if (cleanup.isErr()) console.warn('DevSpace worktree cleanup failed:', cleanup.error.message);
} catch (error) {
  console.warn('DevSpace worktree cleanup failed:', error);
}

const { app, close } = createServer(config);
const httpServer = app.listen(config.port, config.host, () => {
  console.log(`devspace listening on http://${config.host}:${config.port}/mcp`);
  console.log(`public base url: ${config.publicBaseUrl}`);
  console.log(`allowed roots: ${config.allowedRoots.join(', ')}`);
});
configureHttpServer(httpServer);

let shuttingDown = false;
async function shutdown() {
  if (shuttingDown) return;
  shuttingDown = true;
  try {
    await shutdownHttpServer(httpServer, close);
    process.exit(0);
  } catch (error) {
    console.error('DevSpace shutdown failed:', error);
    process.exit(1);
  }
}
process.once('SIGINT', shutdown);
process.once('SIGTERM', shutdown);
