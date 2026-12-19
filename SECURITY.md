# Security & data handling

- This repository contains **no client, personal or licensed market data**. The fund is simulated; ECB reference data is public.
- Never commit credentials, tokens, connection strings or client artefacts. The `.gitignore` blocks common secret patterns, but it is a safety net, not a guarantee — check `git status` before every commit.
- The Power BI project reads local Parquet files through a `FolderPath` parameter. Point it only at folders you control.
- If you find a security issue in this demonstrator, please open a private report via GitHub (Security tab) rather than a public issue with sensitive detail.
