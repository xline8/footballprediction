# MA-BotolaPro full-schema rebuilt input manifest

Source: FotMob warehouse index and selected payloads.
Index selection and sealed-row assertions were performed before payload access.

- Dev: 164 total rows (55 warm-up, 109 scored), SHA-256 `8d0017e3d14d98de5babfa65894ce3273059a866e04655cdd6bfe9729c12de47`
- Sealed: 226 season 2025/2026 rows, SHA-256 `f97c5b9f5a691beb5b2fb38b5e7a1fc33a4429f240dbf4dd036b93b4e9b0aa3a`
- Sealed filter: index-selected 230; excluded for missing stats 4; rows written 226.
- Sealed-season rows in dev selection: 0
- Engine schema: full warehouse fields including all fields read by model.py.
