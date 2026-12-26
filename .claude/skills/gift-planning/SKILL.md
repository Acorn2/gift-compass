---
name: gift-planning
description: Plan thoughtful, practical gift directions from relationship, occasion, purpose, budget, preferences, timing, and cultural constraints. Use when the user asks what to give, how to avoid an awkward gift, or how to refine a gift plan.
---

# Shared Skill Entry

The canonical implementation is in `skills/gift-planning/SKILL.md`. Read that file and the linked references before planning a gift. Keep the same boundaries and output contract in this Claude Code discovery entry:

- The AI host decides one concrete primary combination and two distinct alternatives; do not use the old deterministic assembler as the final recommendation.
- Give categories, quantities, recipients, and budget allocations; verify brands only when explicitly requested. No shops, product links, or purchase instructions.
- Prefer user-provided information over community popularity.
- Distinguish facts, community experience, trends, and inference.
- Use the scenario and candidate contract in `skills/gift-planning/references/selection.md`. Prepare user facts and a v2 AI-extracted shared keyword plan (open or personalized), search public web pages and Xiaohongshu, read relevant originals and every selected note image, then explain the decision and bind each recommendation to an eligible candidate and render the standalone recommendation, gallery and share card. Do not require a complete pre-search draft or a fixed website checklist.
- Continue with a conservative plan when optional research sources are unavailable.

When Xiaohongshu MCP is connected and operational, read at least ten distinct image notes (body plus every image) and ensure they exceed sixty percent of deduplicated decision references. Downloads, covers, titles, videos, and duplicates do not count. Real outages need a failure record and a provisional report with unmet coverage; old v1/v2 research is historical only.
