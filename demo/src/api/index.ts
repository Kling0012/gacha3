// サーバーの API の口（docs/spec-p0.md「フロントエンドが使う API の一覧」）。
// デモは mock.ts を使う。本物にするときは types.ts の Api を fetch で実装して、ここの 1 行を差し替える。
export * from './types.ts'
export { api } from './mock.ts'
