import subprocess
import tempfile
from pathlib import Path


WORKSPACE = Path(__file__).resolve().parents[3] / "frontend" / "src" / "store" / "workspace.ts"
FRONTEND = Path(__file__).resolve().parents[3] / "frontend"


def test_import_json_saves_before_debounce() -> None:
    node_test = r'''
import assert from "node:assert/strict"
import { pathToFileURL } from "node:url"

const { initWorkspace, importJson } = await import(pathToFileURL(process.env.WORKSPACE).href)

await initWorkspace()

const gachaId = "example-gacha"
const listenerId = "example-listener"
const drawId = "example-draw"
const imported = {
  format: "gacha3-local",
  version: 1,
  exported_at: "2026-01-01T00:00:00.000Z",
  name: "読み込み直後のガチャ",
  tags: [],
  gachas: [{
    local_id: gachaId,
    name: "読み込んだガチャ",
    draw_mode: "repeatable",
    probability_mode: "weight",
    pity_count: null,
    pity_rules: [],
    pt: { pt_per_roll: 10, bundles: [], comp_pt: null, haipos_free_rolls: null },
    prizes: [],
  }],
  listeners: [{ local_id: listenerId, name: "リスナー" }],
  draws: [{
    local_id: drawId,
    gacha_local_id: gachaId,
    listener_local_id: listenerId,
    kind: "count",
    pt_spent: 10,
    paid_rolls: 1,
    haipos_rolls: 0,
    at: "2026-01-01T00:00:00.000Z",
    results: [],
  }],
  tallies: {},
}

assert.equal(importJson(JSON.stringify(imported)), null)
await new Promise((resolve) => setTimeout(resolve, 0))

const saved = globalThis.__savedWorkspaces
assert.equal(Array.isArray(saved), true)
assert.equal(saved.length, 1)
assert.equal(saved[0].gachas.some((gacha) => gacha.local_id === gachaId), true)
assert.equal(saved[0].draws.some((draw) => draw.local_id === drawId), true)
'''
    loader = r'''
const vueSource = [
  "export function reactive(value) { return value }",
  "export function ref(value) { return { value } }",
  "export function watch() {}",
].join("\n")

const persistSource = [
  "export async function openStorage() {",
  "  return {",
  '    backend: "memory",',
  "    load: async () => null,",
  "    save: async (workspace) => {",
  "      globalThis.__savedWorkspaces ??= []",
  "      globalThis.__savedWorkspaces.push(JSON.parse(JSON.stringify(workspace)))",
  "    },",
  "  }",
  "}",
].join("\n")

function dataUrl(source) {
  return `data:text/javascript,${encodeURIComponent(source)}`
}

export async function resolve(specifier, context, next) {
  if (specifier === "vue") {
    return { url: dataUrl(vueSource), shortCircuit: true }
  }
  if (specifier.endsWith("/persist.ts")) {
    return { url: dataUrl(persistSource), shortCircuit: true }
  }
  return next(specifier, context)
}
'''

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        loader_path = root / "module-loader.mjs"
        node_test_path = root / "import-immediate-save.test.mjs"
        loader_path.write_text(loader, encoding="utf-8")
        node_test_path.write_text(node_test, encoding="utf-8")
        register = (
            "import { register } from 'node:module';"
            f"register('{loader_path.as_uri()}');"
        )
        result = subprocess.run(
            [
                "node",
                "--no-warnings",
                "--experimental-strip-types",
                f"--import=data:text/javascript,{register}",
                str(node_test_path),
            ],
            cwd=FRONTEND,
            env={"WORKSPACE": str(WORKSPACE), "PATH": "/usr/bin:/bin:/usr/local/bin"},
            text=True,
            capture_output=True,
            check=False,
        )

    if result.returncode != 0:
        details = "\n".join(part for part in (result.stdout, result.stderr) if part)
        raise AssertionError(
            "importJson 直後に 0ms タイマーで保存されていません。\n"
            f"{details}"
        )
