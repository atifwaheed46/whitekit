# Third-Party Notices

Whitekit incorporates and adapts material from third-party open-source projects.

Whitekit as a whole is distributed under the GNU Affero General Public License,
version 3.0 (see LICENSE). Third-party material incorporated into Whitekit
remains subject to the attribution and notice requirements of its own license.

## Pi

Whitekit uses Pi as part of its agent framework.

Project: https://github.com/earendil-works/pi
License: MIT

Copyright (c) 2025 Mario Zechner

The applicable license is reproduced at `LICENSES/MIT-Pi.txt`.

## Mantis

Portions of Whitekit's Capella agentic SAST implementation, specifically the
agent prompts, are derived from the Mantis project.

- Project:         https://github.com/google/mantis
- Upstream commit: 876a0c8c6b92c92f34e0041b7dbbc0e4cccddc52
- Retrieved:       2026-08-25
- License:         Apache License, Version 2.0

The Apache License, Version 2.0 is reproduced at LICENSES/Apache-2.0.txt.

The Mantis-derived files are individually marked with a provenance header and
reside under:

- apps/worker/prompts/partials/      (capella-*.hbs prompt partials)
- apps/worker/prompts/sast/capella/  (prompt templates)

The Mantis-derived material has been substantially modified by Whitekit
for use within Whitekit, including adaptation to Whitekit's agent
architecture and the Pi agent framework.

Copyright and attribution notices from the original Mantis material
remain the property of their respective copyright holders.

Modifications:
Copyright © 2026 Keygraph, Inc.
