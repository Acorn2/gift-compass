# Third-party notice

## xpzouying/xiaohongshu-mcp

Source: <https://github.com/xpzouying/xiaohongshu-mcp>

Pinned release: `v2.5.0` at commit `6583124dfda92312b6bc19a042a6acfae63fe498`

Licensed under the Apache License 2.0; a copy is provided in `LICENSE.upstream`. The plugin distributes local search modifications (`search-wait.patch`, `search_ready.go`) and regression tests. It replaces whole-page stability waiting with bounded query-specific readiness checks. The search-ready-v2 repair also reports whether the result IDs refreshed after each requested filter change. The search-ready-v3 repair also recognizes a transition from nonempty results to a visible, query-matched empty state after old cards disappear. The search-ready-v4 repair checks the active keyword and visible cards on each filter change, propagates verification and login failures, and captures the final feeds with their refresh evidence. The full upstream source and browser extension are not vendored.

The installer verifies the pinned source archive and an isolated Go toolchain using the SHA256 values in `upstream.lock.json`, applies the local modification, and builds the server locally. The login binary remains an official, SHA256-verified release asset. Local build manifests record upstream commit, repair fingerprint, Go version and binary SHA256; they are not upstream release signatures. The original server release digests remain in the lock as upstream provenance, not as the digests of repaired builds.

This is an unofficial integration and does not claim that Xiaohongshu endorses or authorizes it.


## Gift Compass integration

Read-only components adapted from `xiaohongshu-search-skill` at `08ac468d15cfc6e6b5b2c35cb9a5cfe0d8c18ca6` include the MCP client, locking, deadline, private file and image helpers, the build recipe, the search patch and its tests. Gift Compass uses a project-local runtime, an allowlist of three upstream tools, a single search attempt, private history without credentials, and explicit pause recovery. The search overlay distinguishes visible verification, device and frequency signals. The source CLI, its credentials and its token caches are excluded. Coordination with a local installation uses only the research lock and compatible pause markers. Counts and sanitized research history remain local to Gift Compass.

## Scope and modifications

The [root MIT license](../../LICENSE) covers Hresh's original Gift Compass work, including Hresh's own contributions adapted from the companion project above. It does not relicense third-party code. The pinned upstream source, upstream portions of patches, and modifications to the upstream Go service are distributed under [Apache-2.0](LICENSE.upstream). No rights in third-party product photos or brand marks are granted by the root license.

Gift Compass modifies `xiaohongshu/search.go` and `service.go` via `search-wait.patch`. The `readonly-v6-gift` build modifies `main.go` and `mcp_server.go` via `readonly.patch`, replaces `routes.go` with `readonly_routes.go`, and adds an in-memory router test. It restricts the listener to loopback, requires local authentication, registers only login status, search and feed detail, and removes the upstream REST routes. It does not alter the upstream login executable.

The installer downloads Go, Go modules and the login program separately. Their respective licenses remain in effect. The source distribution does not bundle these binaries, the browser or the module cache. Review the actual dependencies and notices before redistributing compiled artifacts.

When updating, compare these files against the recorded revision, retain the local read-only restrictions, and rerun the offline regressions and browser fixtures. The Apache license above covers the identified upstream project.
