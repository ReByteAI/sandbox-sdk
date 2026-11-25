# 1. Send batch write paths in multipart file names

## Context

`Filesystem.write` supports a single destination and a batch of writes with a different Sandbox path for each part. The multipart library on the server side normally treats a filename as a name and can drop directory components.

## Decision

The client sends a single destination in the `path` query parameter. For batch writes it sends each `WriteEntry.path` as that part's multipart filename. The envd endpoint reads the full path with its custom multipart part-name handling. Keep the encoding and decoding compatible when changing the SDK or the endpoint. A test with two files with the same basename in different directories can distinguish path preservation from basename-only handling.

## References

- [`Filesystem.write`, `WriteEntry`, `bodySerializer`](../../src/sandbox/filesystem/index.ts)
- [Portal filesystem tests](../../tests/portal/filesystem.test.ts)
