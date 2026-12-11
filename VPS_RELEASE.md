# VPS Hermes v1.0.1 candidate (2026-12-11)

Official ARM64 base at v1.0.1 (1432f26bd6df5474ce36fb3c77acf4555de283c7).
Carries the v0.23.5/r61 VPS provider, fallback, browser, image and Agent Web
session behavior forward. Keep upstream listener/session ownership and the
new dynamic platform model; Weixin's upload-only patch moves to its separately
pinned official catalog plugin, not the retired bundled adapter.

This source branch does not establish deployment. The tested image, SQLite
migration/restore evidence, and per-instance rollout gates are recorded separately.

# VPS v0.23.1 / r53 maintenance baseline

2026-11-13: rebased deployment integrations on official v0.23.1, 3b421578588243f920886e6fe79a6faa87ea026e. Retained upstream API receipt binding and bot-peer automatic-notice gating while restoring VPS time-reset policy. Official edge-tts 7.3.1 already includes the previous local pin; no dependency lock override needed. Upgrade evidence: /home/ubuntu/ops-checkpoints/hermes-v0231-upgrade-20261113/.

# VPS v0.22.4 / r52 maintenance baseline

2026-10-27 r52 adds async auxiliary adaptation for synchronous external-process clients that
declare `HERMES_SYNC_EXTERNAL_PROCESS`. The wrapper reuses the completion thread adapter,
preserves the process client for cache eviction, and closes/evicts it on cancellation.
Already-async ACP shims and HTTP/native providers retain their existing routing.
The AGY plugin separately declares this capability and adds a conservative wire-only
previous-request anchor for exact brief continuations. Evidence, snapshots and rollout:
`/home/ubuntu/ops-checkpoints/agy-repair-20261027/`.

This branch starts at official `v0.22.4`, commit `4d04303818b61bf3aa09278af48356315515965b`. It carries deployment-specific behavior forward from the verified r50 image, not whole modules from the old release. Production is the pinned Docker image plus the recorded overlay, not an arbitrary worktree HEAD.

Build, exact overlay inventory, release notes, tests, online snapshots, rollout evidence and rollback notes are in `/opt/context/hermes-upgrade-20261022-v0224/`. The maintained build entrypoint is `/opt/docker/hermes-image/scripts/rebuild_local_image.sh`. User homes and credentials must never become build inputs.

## Retained behavior

- Shared external Codex quota policy, bounded account-usage fetch, fallback candidate checks and primary restoration gate; current account-usage refresh behavior remains upstream-owned.
- Administrator-defined fallback chains survive manual model switches; custom provider clients retain their transport; fallback notices remain durable display metadata. Summary generation may walk the existing configured fallback chain without replaying tools.
- One bounded continuation for explicit file requests abandoned as a progress-only response after real fallback, then an honest incomplete result.
- Profile-safe auxiliary token refresh; upstream's scoped cache retirement and explicit auth fallback chain are reused. Vertex still needs the local forced bearer refresh after 401.
- Short-file no-progress detection survives pagination/unrelated calls; terminated identical loops collapse only in model replay. Durable user history is not rewritten.
- Atomic model/provider snapshot restoration across Web and messaging; existing idle/daily rollover, background-work deferral, reason-specific context notes and notifications. API/webhook time rotation stays excluded.
- Weixin CDN proxy only on encrypted upload, Vertex Gemini image plugin (including Nano Banana 2.1), dynamic image ratio/size validation, and outgoing-only Gemini signature sentinel.
- Edge TTS 7.3.1 in the PM-built sealed environment, explicit Feishu/Vertex extras, productivity helpers, LibreOffice/Poppler and Chromium path.

## Removed or reused upstream

The old model catalogs, Codex catalog-client spoof, stacked-skill dispatch changes, Weixin voice-signature workaround, and Codex image-host-model override are not copied. v0.22.4 supplies current models, stacked skills, compatible voice kwargs and a native Codex image endpoint. The early large runtime patch bundles remain historical archives.

The catalog's community `hermes-session-reset-policy` 0.3.0 (`0f2ea5ad995f1e4ba7c92c2dbd21afa868b8ae21`) was inspected, not installed: it explicitly omits the reason-specific auto-reset context/continuity hints that this deployment retains. Do not layer it over the local reset implementation. The upstream retired-policy diagnostic does not know about this VPS override and may print a misleading warning; runtime rollover behavior is covered by the VPS compatibility tests.

## Runtime boundaries

Keep each tenant in its existing container/home and keep OAuth on its existing host bridge. Set `sessions.auto_prune:false` before starting a migrated home. A busy or unknown instance must remain untouched. H9/H10 remain stopped unless explicitly activated separately.

SQLite online snapshots use the image's system Python SQLite 3.53.4; managed Python 3.14.7 links SQLite 3.53.1, which also contains the WAL-reset fix. A WAL read transaction is pinned before copying a busy database so external writes cannot repeatedly restart a large backup.

PM owns the sealed core environment and lock. Building as root rewrites `tools/facts.json` with private permissions; the Docker layer restores read permission for the non-root Hermes user, and a runtime `pm.drift()` check must be empty. System-Python productivity helper dependencies are independent of the core environment.

Agent Web must advertise `client.capabilities` to keep reverse clarify working. Its scoped compatibility change and P1/P2 follow-ups are documented in `agent-web/docs/HERMES_V0224_UPGRADE_COMPATIBILITY.md`.
