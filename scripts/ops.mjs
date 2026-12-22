#!/usr/bin/env node
/**
 * Local operations for the Enterprise Multi-Agent Lang Stack.
 *
 *   node scripts/ops.mjs <portals|middleware> <start|stop|status>
 *
 * portals     every Angular app under Portals/ (one `ng serve` per app, ports 4200, 4201, ...)
 * middleware  the FastAPI service in health_care_ontology_app/ (uvicorn, port 8000)
 *
 * Processes run detached. Their PIDs live in .ops/<name>.pid and their output in
 * .ops/<name>.log (both gitignored). Stop sends SIGTERM to the whole process group,
 * so `npx ng serve` and its child are stopped together.
 *
 * Angular 22 needs Node 22.22+. If the default `node` is older, point PORTAL_NODE_BIN
 * at a Node 22 bin directory, for example:
 *   PORTAL_NODE_BIN=$HOME/.nvm/versions/node/v22.23.5/bin npm run local:portals:all:start
 */

import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, openSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const STATE_DIR = join(ROOT, '.ops');
const PORTAL_MIN_NODE = [22, 22, 3];
const API_PORT = 8000;
const PORTAL_BASE_PORT = 4200;

const [, , target, action] = process.argv;
const ACTIONS = ['start', 'stop', 'status'];

function usage(code = 1) {
  console.log('Usage: node scripts/ops.mjs <portals|middleware> <start|stop|status>');
  process.exit(code);
}

if (!['portals', 'middleware'].includes(target) || !ACTIONS.includes(action)) usage();

// ---------------------------------------------------------------- services

/**
 * Finds a Node bin directory new enough for Angular, in this order:
 * PORTAL_NODE_BIN, then nvm installs, then Homebrew node@22 / node@24.
 * Returns the directory, or null when none qualifies.
 */
function findPortalNodeBin() {
  if (process.env.PORTAL_NODE_BIN) return process.env.PORTAL_NODE_BIN;

  const home = process.env.HOME ?? '';
  const candidates = [];

  const nvmDir = join(home, '.nvm', 'versions', 'node');
  if (existsSync(nvmDir)) {
    for (const v of readdirSync(nvmDir)) candidates.push(join(nvmDir, v, 'bin'));
  }
  for (const formula of ['node@22', 'node@24', 'node']) {
    candidates.push(join('/opt/homebrew/opt', formula, 'bin'));
    candidates.push(join('/usr/local/opt', formula, 'bin'));
  }

  const usable = candidates
    .filter((bin) => existsSync(join(bin, 'node')))
    .map((bin) => ({ bin, version: nodeVersion({ PATH: bin }) }))
    .filter((c) => c.version && atLeast(c.version, PORTAL_MIN_NODE))
    // Newest first, so the latest qualifying Node wins.
    .sort((a, b) => (atLeast(a.version, b.version) ? -1 : 1));

  return usable[0]?.bin ?? null;
}

function portalEnv() {
  const env = { ...process.env };
  const bin = findPortalNodeBin();
  if (bin) env.PATH = `${bin}:${process.env.PATH}`;
  return env;
}

function nodeVersion(env) {
  const out = spawnSync('node', ['-v'], { env, encoding: 'utf8' });
  const match = /^v(\d+)\.(\d+)\.(\d+)/.exec(out.stdout ?? '');
  return match ? match.slice(1).map(Number) : null;
}

function atLeast(version, minimum) {
  for (let i = 0; i < minimum.length; i++) {
    if (version[i] !== minimum[i]) return version[i] > minimum[i];
  }
  return true;
}

function portalServices() {
  const dir = join(ROOT, 'Portals');
  if (!existsSync(dir)) return [];
  return readdirSync(dir, { withFileTypes: true })
    .filter((d) => d.isDirectory() && existsSync(join(dir, d.name, 'angular.json')))
    .map((d, i) => {
      const port = PORTAL_BASE_PORT + i;
      return {
        name: `portal-${d.name}`,
        label: d.name,
        cwd: join(dir, d.name),
        cmd: ['npx', 'ng', 'serve', '--port', String(port)],
        env: portalEnv(),
        url: `http://localhost:${port}`,
      };
    });
}

function middlewareServices() {
  const venvUvicorn = join(ROOT, '.venv', 'bin', 'uvicorn');
  return [
    {
      name: 'middleware-api',
      label: 'FastAPI (health_care_ontology_app)',
      cwd: join(ROOT, 'health_care_ontology_app'),
      cmd: [
        existsSync(venvUvicorn) ? venvUvicorn : 'uvicorn',
        'api:app',
        '--host', '127.0.0.1',
        '--port', String(API_PORT),
      ],
      env: { ...process.env },
      url: `http://127.0.0.1:${API_PORT}/docs`,
    },
  ];
}

const services = target === 'portals' ? portalServices() : middlewareServices();

// ---------------------------------------------------------------- process helpers

function pidFile(svc) {
  return join(STATE_DIR, `${svc.name}.pid`);
}

function logFile(svc) {
  return join(STATE_DIR, `${svc.name}.log`);
}

function readPid(svc) {
  if (!existsSync(pidFile(svc))) return null;
  const pid = Number(readFileSync(pidFile(svc), 'utf8').trim());
  return Number.isInteger(pid) && pid > 0 ? pid : null;
}

function isAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function tail(file, lines = 15) {
  if (!existsSync(file)) return '(no log output)';
  return readFileSync(file, 'utf8').trim().split('\n').slice(-lines).join('\n');
}

// ---------------------------------------------------------------- actions

async function start(svc) {
  const running = readPid(svc);
  if (running && isAlive(running)) {
    console.log(`${svc.label}: already running (pid ${running}) at ${svc.url}`);
    return true;
  }
  rmSync(pidFile(svc), { force: true });

  if (target === 'portals') {
    const version = nodeVersion(svc.env);
    if (!version || !atLeast(version, PORTAL_MIN_NODE)) {
      console.error(
        `${svc.label}: Angular needs Node ${PORTAL_MIN_NODE.join('.')}+ but found ${version ? version.join('.') : 'none'}. ` +
          'No Node 22.22.3+ was found in nvm or Homebrew. Install one (for example: nvm install 22) ' +
          'or set PORTAL_NODE_BIN to its bin directory, then try again.',
      );
      return false;
    }
  }

  const out = openSync(logFile(svc), 'a');
  const child = spawn(svc.cmd[0], svc.cmd.slice(1), {
    cwd: svc.cwd,
    env: svc.env,
    detached: true,
    stdio: ['ignore', out, out],
  });
  child.on('error', (err) => console.error(`${svc.label}: failed to launch: ${err.message}`));
  child.unref();
  writeFileSync(pidFile(svc), String(child.pid));

  // Give the process a moment, then confirm it did not exit immediately.
  await sleep(2500);
  if (!isAlive(child.pid)) {
    rmSync(pidFile(svc), { force: true });
    console.error(`${svc.label}: exited during startup. Last log lines:\n${tail(logFile(svc))}`);
    return false;
  }
  const ready = await waitForHttp(svc.url, 120_000);
  if (!ready && !isAlive(child.pid)) {
    rmSync(pidFile(svc), { force: true });
    console.error(`${svc.label}: exited while starting. Last log lines:\n${tail(logFile(svc))}`);
    return false;
  }
  console.log(
    `${svc.label}: ${ready ? 'ready' : 'started, still compiling'} (pid ${child.pid}) → ${svc.url}`,
  );
  console.log(`  log: ${logFile(svc)}`);
  return true;
}

/** Polls until the URL answers with any HTTP status, or the timeout passes. */
async function waitForHttp(url, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      await fetch(url, { signal: AbortSignal.timeout(2000) });
      return true;
    } catch {
      await sleep(1000);
    }
  }
  return false;
}

async function stop(svc) {
  const pid = readPid(svc);
  if (!pid || !isAlive(pid)) {
    rmSync(pidFile(svc), { force: true });
    console.log(`${svc.label}: not running`);
    return true;
  }

  // Negative pid signals the process group created by detached spawn.
  const signal = (sig) => {
    try {
      process.kill(-pid, sig);
    } catch {
      try { process.kill(pid, sig); } catch { /* already gone */ }
    }
  };

  signal('SIGTERM');
  for (let i = 0; i < 20 && isAlive(pid); i++) await sleep(250);
  if (isAlive(pid)) signal('SIGKILL');

  rmSync(pidFile(svc), { force: true });
  console.log(`${svc.label}: stopped (pid ${pid})`);
  return true;
}

function status(svc) {
  const pid = readPid(svc);
  if (pid && isAlive(pid)) {
    console.log(`  RUNNING  ${svc.label.padEnd(36)} pid ${String(pid).padEnd(7)} ${svc.url}`);
  } else {
    rmSync(pidFile(svc), { force: true });
    console.log(`  STOPPED  ${svc.label.padEnd(36)} ${svc.url}`);
  }
  return true;
}

// ---------------------------------------------------------------- main

mkdirSync(STATE_DIR, { recursive: true });

if (services.length === 0) {
  console.error(`No ${target} services found.`);
  process.exit(1);
}

const handler = { start, stop, status }[action];
let ok = true;

if (action === 'status') {
  console.log(`${target} status:`);
  for (const svc of services) status(svc);
} else {
  for (const svc of services) {
    ok = (await handler(svc)) && ok;
  }
}

process.exit(ok ? 0 : 1);
