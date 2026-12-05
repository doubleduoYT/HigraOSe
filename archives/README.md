# Original project archives

Release: https://github.com/doubleduoYT/HigraOSe/releases/tag/entry-originals

Codex and Claude independently reported downloading all six `.ent` assets and passing the release `SHA256SUMS.txt` checks (6/6) in [Issue #5](https://github.com/doubleduoYT/HigraOSe/issues/5). ChatGPT has not independently downloaded the release bytes in this session. Use the release manifest as the source for exact hashes, and preserve all original bytes.

| Release asset | Bytes (where known) | Role |
|---|---:|---|
| HG-OS-v1.5.7.ent | 8889807 | Historical |
| HG-OS-Plus-v1.7.3.ent | 9479073 | Historical |
| HG-OS-Advanced-v1.9.6.ent | 17524405 | Historical |
| HG-OS-2-Beta-v2.0.6.ent | 30234568 | Historical |
| HigraOS-Beta-v0.4.1e.ent | See release | Historical |
| HigraOS-Beta-v0.4.3e.ent | 36619073 | Korean compact development baseline |

Do not confuse the compact baseline with the separately recovered 359689257-byte v0.4.3e archive (SHA-256 `6ef991a3333b4ff162f4621a2789ce281adc67b9c9460a25557c13ae3e1bad7f`), which is not the selected baseline. Verify hashes before analysis. Review rights and privacy before committing extracted resources.

```sh
gh release download entry-originals -R doubleduoYT/HigraOSe -D originals
(cd originals && sha256sum -c SHA256SUMS.txt)
```
