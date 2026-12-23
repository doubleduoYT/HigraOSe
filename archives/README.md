# Original project archives

Release: `entry-originals` — **draft since 2026-12-23, push access required** (#19). The former public download URLs now return 404 to anonymous clients. Do not re-publish it; the assets still hold third-party user data in cloud/real-time lists and variables (KI-017).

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

A draft release is not reachable by tag over the public URL, by anonymous API, or by `curl`. Both authenticated paths below were verified to still work after the change:

```sh
# needs push access on doubleduoYT/HigraOSe
gh release download entry-originals -R doubleduoYT/HigraOSe -D originals
(cd originals && sha256sum -c SHA256SUMS.txt)

# fallback if the tag lookup fails on a draft; asset ids are in the release JSON
gh api repos/doubleduoYT/HigraOSe/releases/assets/<asset-id> \
  -H "Accept: application/octet-stream" > originals/<name>.ent
```

Downloaded originals stay out of the repository and out of any log, issue, pull request or commit. Work on a sanitized copy (`tools/ent_sanitize.py`, `privacy/policy.json`) wherever the task allows it.
