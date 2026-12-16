# rebyte-sandbox

## 0.4.0

### Minor Changes

- `Sandbox.create(template, { timeoutMs, onTimeout: 'kill' })` asks RVM to delete the sandbox when its deadline passes instead of pausing it. Omitting `onTimeout` keeps the pause behaviour. `connect()` without `timeoutMs` marks its timeout as implicit so a kill deadline is not extended (needs RVM rvm-v0.3.24 or later).

## 0.3.1

### Patch Changes

- Update CLI to use workspace dependency for SDK during development
