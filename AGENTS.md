# Repository guidance

This project manages evidence review and disclosure records for one private workspace.

- Keep scope authorization and finding transitions deterministic and covered by tests.
- Consider evidence, notes, and imported material untrusted. Provider prompts accept only allowlisted metadata and a fixed advisory output schema.
- Keep software and web intake contracts distinct. Both use the shared workflow and case store.
- Keep authentication in front of all case data, including download and export routes.
- Keep third-party secrets in runtime settings. Use synthetic fixtures and intercepted provider requests in tests.
- Run backend tests, lint, and type checks and the frontend test and build commands before reporting verification.
