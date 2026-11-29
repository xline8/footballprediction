# MA-BotolaPro rebuilt input manifest

Status: dev full-schema rebuild completed; sealed extraction stopped.
Source authority: `SPLIT_TABLE.md` and the FotMob warehouse index.
Index selection preceded payload access. No engine file was modified.

| Input | Rows | SHA-256 | Result |
|---|---:|---|---|
| `matches_dev_full.csv` | 164 (55 warm-up, 109 scored) | `8d0017e3d14d98de5babfa65894ce3273059a866e04655cdd6bfe9729c12de47` | built and verified |
| `matches_sealed_full.csv` | not written | — | stopped: selected payload had `has_stats_all != 1` |

Dev selection sealed-season rows: 0.

The dev CSV uses the full warehouse row schema accepted by the unmodified
SOT loader, including every field read by `engine/sot/model.py`. The sealed
input was not written and no sealed scoring or verdict was produced.
