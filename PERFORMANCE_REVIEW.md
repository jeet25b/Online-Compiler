# Performance review

Confirmed in code: history requests open dedicated Oracle connections and run count plus page queries; overlapping own-history reloads previously started redundant connections. Added an in-flight guard. Background connection status polling previously continued every 15 seconds in hidden tabs; it now pauses until visible (the existing visibility handler refreshes on return). Existing page size is 50, and schema-history API defaults to 100, bounded to 1000.

Waitress already runs eight threads. Increasing threads without measurements could overload database connections and memory, so it remains unchanged. SQL execution and Gmail/Brevo requests remain synchronous; slow Oracle calls and 15-second email timeouts can occupy workers. PostgreSQL session/authentication work occurs on protected navigation, including the tab capability handshake. Those security checks remain intact.

Added SlowRequestMiddleware. Render will emit warnings for requests taking at least two seconds, with method, route pattern, status and duration only. No SQL, identifiers, query strings or credentials are logged. Use these logs to distinguish history, status, execution and email bottlenecks. Production latency and concurrency have not been benchmarked; no load test was run against users or their databases. Deploy before measuring.

Potential next work after measurements: dedicated history connection reuse with safe connection/session invalidation, an index on PORTAL_SQL_HISTORY(PORTAL_USER, EXECUTED_AT, HISTORY_ID) after checking schema privileges and existing indexes, and durable asynchronous email delivery. No Oracle schema changes or hosting-plan changes were performed in this review.
