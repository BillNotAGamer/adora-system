import { config } from "zod/v4/core";

// Runs before any page code builds a schema. Zod otherwise probes `eval` to speed up parsing,
// which the Content-Security-Policy blocks and reports on every page.
config({ jitless: true });
