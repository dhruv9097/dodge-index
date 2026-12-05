"use client";

// DuckDB-WASM, loaded from jsDelivr at runtime so the ~30 MB of wasm builds never enter the repo or the
// deploy. The browser fetches one build (~7 MB) the first time the explorer opens, then caches it.
const VERSION = "1.32.0";
const CDN = `https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@${VERSION}/+esm`;

export type Row = Record<string, unknown>;
export type Query = (sql: string, params?: unknown[]) => Promise<Row[]>;

/* eslint-disable @typescript-eslint/no-explicit-any */
let ready: Promise<Query> | null = null;

// A plain `import(url)` would be rewritten by the bundler; this keeps it a native browser import.
const nativeImport = new Function("u", "return import(u)") as (u: string) => Promise<any>;

async function init(): Promise<Query> {
  const duckdb = await nativeImport(CDN);
  const bundle = await duckdb.selectBundle(duckdb.getJsDelivrBundles());
  const workerUrl = URL.createObjectURL(
    new Blob([`importScripts("${bundle.mainWorker}");`], { type: "text/javascript" }),
  );
  const db = new duckdb.AsyncDuckDB(new duckdb.ConsoleLogger(duckdb.LogLevel.WARNING), new Worker(workerUrl));
  await db.instantiate(bundle.mainModule, bundle.pthreadWorker);
  URL.revokeObjectURL(workerUrl);
  const url = new URL("/data/answers.parquet", window.location.origin).toString();
  await db.registerFileURL("answers.parquet", url, duckdb.DuckDBDataProtocol.HTTP, false);
  const conn = await db.connect();
  await conn.query("CREATE TABLE answers AS SELECT * FROM 'answers.parquet'");
  return async (sql, params = []) => {
    const stmt = await conn.prepare(sql);
    try {
      const table = await stmt.query(...params);
      return table.toArray().map((r: any) => r.toJSON());
    } finally {
      await stmt.close();
    }
  };
}

/** One shared connection with the answers table loaded. */
export function getDb(): Promise<Query> {
  if (!ready) ready = init().catch((e) => ((ready = null), Promise.reject(e)));
  return ready;
}
