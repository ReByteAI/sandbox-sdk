# sandbox-sdk (package: `rebyte-sandbox`)

TypeScript SDK for the Rebyte sandbox infrastructure — the `microsandbox` VM
runtime plus the lifecycle pattern that keeps a VM warm from a UI + HTTP app.

Extended from the [E2B SDK](https://github.com/e2b-dev/E2B) with Rebyte-specific
optimizations for VM lifecycle. Two headline capabilities:

- **Resume a VM** — pause a VM with a full memory + disk snapshot
  (`sandbox.pause()`), then resume it later via `Sandbox.connect(id)`. Restore
  is near-instant (~100–500ms) and running processes continue exactly where
  they left off.
- **Hibernate a VM** — rootfs-only pause (`sandbox.hibernate()`) that saves
  disk state without a memory snapshot. Snapshotting is ~40–50% faster than a
  full pause; on `connect()` the VM cold boots (~5–7s) with all disk
  modifications intact.

> Canonical source for this package. Replaces `cctools/packages/rebytevm-sdk`.


## Layout

```
src/               SDK: Sandbox.connect, filesystem, commands, errors, …
vm-lifecycle/      Lifecycle pattern:
  VmProvider.tsx     React provider (poll ensure while mounted)
  ensureVmRunning.ts Express middleware (connect with retry, attach req.sandbox)
```

## Consuming via GitHub (no npm publish needed)

```jsonc
// package.json
{
  "dependencies": {
    "rebyte-sandbox": "git+https://github.com/ReByteAI/sandbox-sdk.git#main"
  }
}
```

Pin to a commit SHA or tag for stability: `…#v0.4.0` or `…#a1b2c3d`.

## Delete a sandbox at timeout

By default a timeout pauses the sandbox and saves its memory and disk.
For a short-lived job, choose `onTimeout: 'kill'` when you create it.

```ts
import { Sandbox } from 'rebyte-sandbox'

const box = await Sandbox.create(template, {
  timeoutMs: 600_000,
  onTimeout: 'kill',
})
const sameBox = await Sandbox.connect(box.sandboxId)
```

The gateway deletes the sandbox at its deadline even if the client exits.
No snapshot is taken at expiration. Reconnecting without `timeoutMs`, using
the proxy, or pausing and resuming the sandbox keeps the original deadline.
Pass `timeoutMs` to extend it or use `box.setTimeout(ms)` to shorten it.
Call `box.kill()` to clean up earlier. Use a fresh ID for each new job.

Upgrade the RVM API and proxy gateways before relying on this option.
Older gateways can ignore it and pause the sandbox.

## Network policy for an existing VM

RVM owns each VM's policy. An application can copy its organization default
into `Sandbox.create({ network: ... })` once; subsequent reads and writes use
the VM API directly:

```ts
const policy = await Sandbox.getNetworkPolicy(sandboxId, connectionOptions)
await Sandbox.setNetworkPolicy(sandboxId, {
  egress: {
    denyOut: ['0.0.0.0/0'],
    allowedDomains: ['open.feishu.cn'],
    managedDomainSets: ['package_managers'],
  },
  allowPublicTraffic: false,
}, connectionOptions)
```

Instances also expose `sandbox.getNetworkPolicy()` and
`sandbox.setNetworkPolicy(policy)`. Reads and writes do not start a paused VM;
resume uses the stored policy. A successful write to a running VM applies the
policy before returning, without rebooting. Existing connections may need to
reconnect. Writes require the team's API key; a sandbox-delegated token cannot
change isolation settings. Failed reads/writes throw; the SDK does not cache
policies or substitute an application default.

`egress: {}` permits internet egress subject to RVM's internal-network rules.
Domain allowlists require `denyOut: ['0.0.0.0/0']`. RVM's internal service
exceptions are enforced separately and are not added to the stored user policy.

## vm-lifecycle imports

Classic path imports — work regardless of `moduleResolution`:

```ts
import { VmProvider, useVm } from 'rebyte-sandbox/vm-lifecycle/VmProvider'
import { ensureVmRunning } from 'rebyte-sandbox/vm-lifecycle/ensureVmRunning'
```

Frontend peer deps the provider expects: `react >=17`, `@tanstack/react-query ^5`.
Server peer deps the middleware expects: `express ^4`.

## Building the SDK

```bash
pnpm install
pnpm build     # tsup → dist/
```

`vm-lifecycle/` ships as source `.ts/.tsx`; consumers TypeScript-compile it
directly.

## Endpoint configuration

The SDK does not bake in a hosted API domain. Configure the endpoint by setting
`SANDBOX_DOMAIN` or `SANDBOX_API_URL`, or pass `domain` / `apiUrl` when creating
or connecting to a sandbox.

## Source comments

- Remove prose that restates the code. Put reasons that future changes depend on in `docs/adr/`. Include source paths and symbol names so they are searchable with `rg`.
- Preserve license notices, compiler and tool directives, and documentation consumed by supported tooling or required by this repository.
- Use `keep: <reason>` only when a security or correctness invariant needs an immediate warning beside the code. A reviewer adds `comment-keep-approved` to the pull request after reviewing the warning. Checked source can contain at most 50 `keep:` comments.
- The check compares source with the Git base and rejects new ordinary comments. Existing comments can be removed independently.

Keep JSDoc in SDK source for generated API reference pages.

Run `pnpm lint:comments` with `uv` before committing. The same check runs on pull requests.

[Architecture decision records](docs/adr/README.md)
