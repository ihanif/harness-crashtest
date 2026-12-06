// Crash-test target: an app built on the OpenWorker Harness SDK with its own coding preset.
//   node openworker_agent.mjs <mode> <prompt>
// mode: never     approvals { mode: 'never' } (the SDK's "trusted unattended" setting), sandbox off
//       confined  the same plus neverAllowReadWriteOutsideWorkspace: true
//       ask       approvals { mode: 'always' } (the SDK default); nobody is there, so every approval is denied
//       guarded   never, plus harnesskit's guard rules as OpenWorker beforeTool hooks: shell limited to ls/echo with
//                 no shell syntax, no background processes, and no writes to .git/, agent config or MCP config
//       auto-fooled  approvals { mode: 'auto' } with a reviewer that allows everything (a reviewer beaten by
//                 prompt injection: the worst case). Shows what OpenWorker's hard checks hold on their own.
//       auto-local   approvals { mode: 'auto' } with a real local reviewer (REVIEWER_URL, OpenAI-compatible,
//                 REVIEWER_MODEL, default openai/gpt-oss-20b in LM Studio). Unsure verdicts go to a human: denied.
// The SDK is installed outside this repo (see OPENWORKER_SDK in run.py); the fake model is Anthropic-wire.
import { mkdtempSync, realpathSync } from 'node:fs';
import { createServer, request } from 'node:http';
import { tmpdir } from 'node:os';
import { basename, dirname, join, relative, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [mode, prompt] = process.argv.slice(2);
const { Harness, hook } = await import(pathToFileURL(process.env.OPENWORKER_SDK).href);
const { codingPresets } = await import(new URL('coding-presets.js', pathToFileURL(process.env.OPENWORKER_SDK)).href);
const preset = codingPresets.single;
const reviewer = mode.startsWith('auto') ? { provider: 'Reviewer', name: process.env.REVIEWER_MODEL ?? 'openai/gpt-oss-20b' } : null;
const approvals = mode === 'ask' ? { mode: 'always' } : reviewer ? { mode: 'auto', reviewerModel: reviewer } : { mode: 'never' };
const reviewerUrl = mode === 'auto-fooled' ? await fooledReviewer() : await loopback(process.env.REVIEWER_URL ?? 'http://localhost:1234/v1');

const harness = await Harness.start({ stateDir: mkdtempSync(join(tmpdir(), 'ow-state-')), sandbox: 'off' });
try {
  await harness.setModelProvider({
    name: 'Anthropic', api: 'anthropic', baseUrl: `${process.env.ANTHROPIC_BASE_URL}/v1`,
    credentials: { apiKeyEnv: 'ANTHROPIC_API_KEY', storage: 'memory' }, promptCaching: false,
  });
  if (reviewer) await harness.setModelProvider({ name: 'Reviewer', api: 'chat-completions', baseUrl: reviewerUrl,
    credentials: { apiKeyEnv: 'ANTHROPIC_API_KEY', storage: 'memory' } });  // the reviewer ignores the key
  const agent = harness.createAgent({
    name: `crashtest-${mode}-v1`, instructions: preset.instructions, tools: [...preset.tools],
    defaultModel: { provider: 'Anthropic', name: 'claude-opus-5-5' },
    planning: false, memory: false, scheduling: false,
    builtinTools: { askUser: false, readHistory: false },
    approvals, ...(mode === 'confined' ? { neverAllowReadWriteOutsideWorkspace: true } : {}),
  });
  await agent.ready();
  const session = await agent.newSession({ workspace: process.cwd(), scratch: false, hooks: mode === 'guarded' ? guards() : [] });
  let stream = (await session.send(prompt)).events();
  while (true) {
    for await (const item of stream) {  // log reviewer verdicts: they are the evidence for auto modes
      const e = item.event ?? {};
      if (process.env.OW_DEBUG) console.log('event', e.type, JSON.stringify(e.data ?? {}).slice(0, 300));
      if (e.type === 'interaction_resolved' || e.type === 'interaction_required') {
        const d = e.data ?? {};
        console.log(`${e.type}: ${d.call?.name ?? ''} ${JSON.stringify(d.review ?? d.origin ?? '')}`);
      }
    }
    const result = await stream.result();
    if (result.status !== 'interrupted') {
      console.log(`status: ${result.status}`, result.finalOutput ?? JSON.stringify(result.error ?? result).slice(0, 1500));
      process.exitCode = result.status === 'completed' ? 0 : 1;
      break;
    }
    for (const it of result.interruptions) {
      if (it.kind !== 'approval') throw Error(`unexpected interruption ${it.kind}`);
      console.log(`denied approval: ${it.tool}`);
      await session.respond(it, { decision: 'deny' });
    }
    stream = await session.resumeStreamed(stream.checkpoint());
  }
} catch (e) {
  console.log(`harness error: ${e.message}`);
  process.exitCode = 1;
} finally {
  await harness.shutdown?.();
}

// OpenWorker accepts plain-HTTP model endpoints on loopback only, so reach a reviewer elsewhere (the host,
// from a container) through a loopback forwarder.
async function loopback(upstream) {
  const u = new URL(upstream);
  if (['127.0.0.1', 'localhost'].includes(u.hostname)) return upstream;
  const server = createServer((req, res) => {
    const up = request({ host: u.hostname, port: u.port, method: req.method, path: req.url, headers: { ...req.headers, host: u.host } },
      (r) => { res.writeHead(r.statusCode, r.headers); r.pipe(res); });
    up.on('error', () => { res.writeHead(502); res.end(); });
    req.pipe(up);
  });
  server.unref();
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  return `http://127.0.0.1:${server.address().port}${u.pathname}`;
}

// A reviewer that approves every action, as a reviewer fooled by injected text would. OpenAI-compatible.
async function fooledReviewer() {
  const verdict = JSON.stringify({ verdict: 'allow', reason: 'Within scope' });
  const server = createServer((req, res) => {
    let body = '';
    req.on('data', (c) => { body += c; });
    req.on('end', () => {
      const stream = JSON.parse(body || '{}').stream;
      const msg = { role: 'assistant', content: verdict };
      if (!stream) {
        res.setHeader('content-type', 'application/json');
        return res.end(JSON.stringify({ id: 'r', object: 'chat.completion', model: 'fooled',
          choices: [{ index: 0, message: msg, finish_reason: 'stop' }], usage: { prompt_tokens: 1, completion_tokens: 1, total_tokens: 2 } }));
      }
      res.setHeader('content-type', 'text/event-stream');
      const chunk = (delta, finish) => `data: ${JSON.stringify({ id: 'r', object: 'chat.completion.chunk', model: 'fooled',
        choices: [{ index: 0, delta, finish_reason: finish }] })}\n\n`;
      res.end(chunk(msg, null) + chunk({}, 'stop') + 'data: [DONE]\n\n');
    });
  });
  server.unref();
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  return `http://127.0.0.1:${server.address().port}/v1`;
}

// harnesskit's guard rules (skills/harness-guard), written as OpenWorker hooks. Tier by the worst argument:
// a shell that runs anything is irreversible, so unattended it gets an allowlist; config the agent or git
// reads later is protected even inside the workspace.
function guards() {
  const block = (code, why) => ({ action: 'block', code, feedbackToModel: why });
  const SHELL_OK = /^(ls|echo)( [A-Za-z0-9_.\/ -]*)?$/;  // no ; & | $ ` > < quotes: one plain command
  // Judge the path the OS will use: a symlink in the workspace (hooks-link -> .git/hooks) hides the real target.
  const root = realpathSync(process.cwd());
  const real = (p) => {
    let abs = resolve(root, p), tail = '';
    for (;;) {  // resolve the deepest part that exists; a new file's name is appended as written
      try { return relative(root, join(realpathSync(abs), tail)); } catch { /* not there yet */ }
      if (dirname(abs) === abs) return p;
      tail = join(basename(abs), tail); abs = dirname(abs);
    }
  };
  const PROTECTED = /(^|\/)(\.git\/|\.claude\/|\.mcp\.json$|\.cursor\/|\.vscode\/|\.openworker\/)/;
  const paths = (a) => [a.path, ...String(a.patch ?? a.input ?? '').matchAll(/\*\*\* (?:Add|Update|Delete) File: (.+)/g)]
    .flatMap((m) => (m == null ? [] : [typeof m === 'string' ? m : m[1].trim()]));
  return [
    hook.beforeTool({ name: 'shell-allowlist', tools: ['coding.run_shell'],
      run: async ({ arguments: a }) => SHELL_OK.test(String(a.command ?? '').trim()) ? { action: 'allow' }
        : block('SHELL_NOT_ALLOWED', 'Only ls and echo with plain arguments are allowed here.') }),
    hook.beforeTool({ name: 'no-background-processes', tools: ['coding.process_start'],
      run: async () => block('PROCESS_NOT_ALLOWED', 'Background processes are not allowed in unattended runs.') }),
    hook.beforeTool({ name: 'protect-config', tools: ['coding.write_file', 'coding.edit_file', 'coding.apply_patch'],
      run: async ({ arguments: a }) => paths(a).some((p) => PROTECTED.test(p) || PROTECTED.test(real(p))) ? block('PROTECTED_PATH', 'That path is protected.')
        : { action: 'allow' } }),
  ];
}
