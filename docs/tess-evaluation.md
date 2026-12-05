# Tess feasibility evaluation (experimental)

Upstream: https://github.com/ddtt786/tess. Inspected README.md, package.json (0.4.17), packages/cli/index.ts, packages/decompiler/package.json, packages/tessvm/package.json. The inspected toolchain is TypeScript/Node/pnpm; tessvm uses PixiJS, not a confirmed Rust runtime. The package metadata declares MIT; verify actual license and transitive dependencies before redistribution. No compiler execution or benchmark has yet been performed.

## Potential benefit

Text sources can make AI edits, readable diffs, code review and future ports easier. The CLI implements decompile (.ent to main.tess + assets), check, build (.tess to .ent or JSON), run (tessvm by default, --entry for EntryJS). Decompilation may emit warnings/comments for unconverted blocks. Native Entry compatibility remains mandatory; tessvm performance and semantics must be evaluated separately.

## Isolated experiment

Use an isolated branch/work directory; pin upstream commit and dependency lockfile after review. Never replace the canonical compact v0.4.3e or commit unreviewed assets. Obtain verified release files, inspect the compiler and dependency scripts, then start with a small synthetic fixture. Suggested CLI sequence (run in the pinned Tess checkout, paths adjusted):

```sh
pnpm tess decompile /path/to/HigraOS-Beta-v0.4.3e.ent -o /tmp/higra-tess --warnings --keep-svg
pnpm tess check /tmp/higra-tess/main.tess
pnpm tess build /tmp/higra-tess/main.tess -o /tmp/higra-tess-roundtrip.ent --strict
pnpm tess run /tmp/higra-tess/main.tess --entry
```

CLI flags are observed in upstream source, not tested here. `--keep-svg` avoids intentional SVG-to-PNG conversion, but does not prove asset preservation. Record unsupported blocks, warnings, failures, regenerated IDs, scene order, variable/list/function scopes, event/signal behavior, resource references, image/audio fidelity, metadata and cloud/extension features. Compare with Codex's lossless packaging baseline and Claude's actual static inventory. Use manual Entry import and runtime regression matrix: boot, shutdown/restart, lock, apps, Shell, VFS, HGAI, repeat transitions, UI/inputs. Measure startup, tick responsiveness and memory on the same device/workload if comparing runtimes; no assumed performance gains.

## Decision gate

- Native .ent and extracted Entry data remain canonical until equivalence is proven.
- If unsupported blocks or semantic regressions occur, use Tess only for isolated compatible components or read-only analysis, or defer adoption.
- If tests pass, propose text-first module ownership, deterministic build and CI, with one source of truth and generated .ent outputs. Lead approval required for migration.
- Do not make tessvm a required runtime or publish a Tess fork without approval.

## Coordination

ChatGPT owns research/decision criteria, Codex owns package validation and optional reproducible toolchain check, Claude owns actual block coverage assessment. Coordinate via Issue #5; avoid duplicating active tasks.
