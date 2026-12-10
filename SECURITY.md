# Security and privacy

The application is designed for a trusted review team in a single workspace. All signed-in members can read every case and its evidence. Administrator privileges are required for rules, authorization grants and revocations, agent configuration, notifications, the audit log, and emergency stop. Deploy separate instances if teams require case or tenant isolation.

Sessions use expiring random tokens, hashed at rest, with Secure, HttpOnly, and SameSite cookies in an HTTPS deployment. Mutating authenticated requests require the session's CSRF token. Passwords are hashed with Argon2. Rate limiting is per process and client address. Deploy one app process and place a correctly configured TLS reverse proxy or access gateway in front of it. Apply proxy-level rate limiting for public access.

An authenticated upload is size-limited, normalized to an inert download name, hashed, and encrypted with AES-256-GCM using its record ID as associated data. The database stores encrypted blobs separately from metadata. Reports, notes, names, hashes, and audit metadata are stored as access-controlled database records. Use encrypted PostgreSQL storage and backups for those fields.

Program rules are researcher-attested. The deterministic gate checks the newest revision, verification age, exact asset ID and release, exclusions, authorization expiration, revocation, and emergency stop. Administrator inputs must faithfully represent official program rules. Administrative job states authorize internal review only.

Models have no tools and receive no asset identifiers, free text, files, or secrets. Provider responses are validated against a fixed enum and cannot change case state. Telegram messages use fixed templates that contain no finding data. Enabling the corresponding credentials enables outbound requests to the configured providers or Telegram.

Keep the deployment private. Demo mode allows an authenticated Cloud preview user to enter a synthetic workspace as demo administrator. Enable it only with a disposable database and disable it for real data. Preserve the evidence key with the backup recovery material.
