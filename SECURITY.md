# Security Notes

- Run as the dedicated `iran2telegram` system user, never as root.
- Keep `.env`, Telegram session files and all messenger credentials private.
- Use explicit per-source chat/room allowlists. Avoid `*` unless every accessible chat is intended.
- Media retrieval is HTTPS-only, size-bounded, does not follow redirects, and pins DNS resolution to globally routable addresses to reduce SSRF/DNS-rebinding exposure.
- Temporary media is stored in per-message directories and removed after processing.
- systemd enables `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp` and limits writable paths.
- SQLite uses WAL and FULL synchronous durability. Delivery across Telegram and the local database is not atomic; a crash after remote delivery but before local commit can result in a duplicate on retry.
- Third-party adapters (iGap Bot package and SplusPy) expand the supply-chain and protocol risk. Pin and review dependencies before production use.
- Eitaa's inbound getUpdates adapter is experimental and not backed by a confirmed stable official inbound API contract.
