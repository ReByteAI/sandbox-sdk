import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { Sandbox } from '../../src'

const connection = { apiUrl: 'https://sandbox.invalid' }
const requests: { path: string; body: Record<string, unknown> }[] = []

beforeEach(() => {
  requests.length = 0
  vi.stubEnv('E2B_DEBUG', 'false')
  vi.stubGlobal(
    'fetch',
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const request = new Request(input, init)
      requests.push({
        path: new URL(request.url).pathname,
        body: await request.json(),
      })
      return Response.json({
        sandboxID: 'box',
        templateID: 'template',
        envdVersion: '0.2.0',
      })
    }
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

test('default create retains the legacy pause request', async () => {
  await Sandbox.create('template', connection)
  expect(requests[0]).toMatchObject({
    path: '/sandboxes',
    body: { templateID: 'template', timeout: 300, autoPauseMode: 'pause' },
  })
  expect(requests[0].body).not.toHaveProperty('onTimeout')
})

test('explicit pause works with the default template overload', async () => {
  await Sandbox.create({ ...connection, onTimeout: 'pause' })
  expect(requests[0].body).toMatchObject({
    templateID: 'base',
    autoPauseMode: 'pause',
    onTimeout: 'pause',
  })
})

test('create sends the kill policy and rounds milliseconds up to seconds', async () => {
  await Sandbox.create('template', {
    ...connection,
    sandboxId: 'box',
    timeoutMs: 1501,
    onTimeout: 'kill',
  })
  expect(requests[0]).toMatchObject({
    path: '/sandboxes',
    body: {
      sandboxID: 'box',
      templateID: 'template',
      timeout: 2,
      onTimeout: 'kill',
    },
  })
  expect(requests[0].body).not.toHaveProperty('autoPauseMode')
})

test('an explicit kill action takes precedence over legacy pause options', async () => {
  await Sandbox.create('template', {
    ...connection,
    autoPauseMode: 'hibernate',
    onTimeout: 'kill',
  })
  expect(requests[0].body.onTimeout).toBe('kill')
  expect(requests[0].body).not.toHaveProperty('autoPauseMode')
})

test('static and instance connect distinguish an idle window from explicit renewal', async () => {
  const box = await Sandbox.create('template', {
    ...connection,
    timeoutMs: 10_000,
    onTimeout: 'kill',
  })
  await box.connect()
  await Sandbox.connect('box', connection)
  await box.connect({ timeoutMs: 300_000 })
  await Sandbox.connect('box', { ...connection, timeoutMs: 4250 })

  for (const { path, body } of requests.slice(1)) {
    expect(path).toBe('/sandboxes/box/connect')
    expect(body).not.toHaveProperty('onTimeout')
  }
  const timeouts = requests
    .slice(1)
    .map(({ body }) => [body.timeout, body.timeoutIsDefault])
  expect(timeouts).toEqual([
    [300, true],
    [300, true],
    [300, false],
    [5, false],
  ])
})
