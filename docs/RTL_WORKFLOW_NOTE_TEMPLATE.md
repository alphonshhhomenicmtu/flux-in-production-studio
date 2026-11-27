# RTL Störtebeker: one-page FLUX workflow note

Track: RTL Deutschland, Klaus Störtebeker (linear TV / RTL+ / vertical drama). One track only. Babelsberg is not this entry.

- Mode: {{mode}}
- Output: {{out_dir}}
- Credit ledger cap: ${{max_usd}} (hard ceiling $250). Estimated package: ${{estimated_cost_usd}}. Recorded spend: ${{total_spent_usd}}.
- Character anchor: {{anchor_shot_id}} · model {{anchor_model}} · seed {{anchor_seed}} · request_id {{anchor_request_id}} · file {{anchor_path}}
- Reference image chained into the stills: {{reference_image}}

## Shots

{{shot_table}}

## Prompt diffs against the character anchor

{{prompt_diffs}}

## 1080p24 cinema cut

```bash
{{ffmpeg_command}}
```

Script path: {{ffmpeg_script}}

All image and video generation in live mode goes through the Black Forest Labs FLUX API. Dry-run request ids are local mocks and are not billed.
