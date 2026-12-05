# StudentOS architecture and prototype assessment

## Product decisions

The original ZIP is a reference snapshot. Its SHA-256 is 8a34e47af61e92ba930612fd8d2cf23acdbb9d4f58260ba7f6f45db0060e0fb0. Review covered the manifest, entry points, types, context, navigation shell, page components, extraction service, fixtures, and included screenshot. The screenshot shows project files. The assessment of the UI comes from source inspection. This project imports no prototype code, assets, packages or database.

| Prototype area | What to retain | Implementation decision |
|---|---|---|
| Dashboard, sidebar, settings | Move from a daily priority to its underlying record. Use mobile navigation and persistent appearance preferences. | Fetch records for the active page. Sessions and preferences live on the server. |
| Inbox and connected accounts | Source, sender, read state, manual WhatsApp capture, original link, one action to create a task | Separate imported content from user labels. Create a task only after the user saves the form. |
| Tasks and calendar | Filters, status changes, event editing and source context | Use validated timestamps, UTC storage, per-user display zone, durable reminders and repeat rules. |
| Announcements | Submission, review, publishing and acknowledgement | Authorize on each request. Apply institution, role, department and course predicates before retrieval. |
| Campus promotions and shortcuts | Browse opportunities, save items and get back to institutional tools | Store expiry, registration links and deadlines. Keep institution links distinct from personal links. |
| Analytics | A quick count of workload and communications | Query owned rows. Empty accounts start at zero. |
| Authentication | Four useful user roles | Replace the login role picker with email verification and email-bound institution invitations. |

The React context persisted a shared demo state in localStorage and defaulted the authenticated flag to true. The provider actions changed local state. Demo calendars and extraction logic used fixed November 2026 dates. External previews and seeded activity charts could not demonstrate provider delivery or individual ownership. The source manifest supplied build scripts and no automated test script.

## Runtime

The browser serves native ES modules and CSS. FastAPI serves the interface and JSON API on the same origin. The API validates typed inputs and checks membership from the database on each authenticated request. SQLite provides a single-machine development database. PostgreSQL is the deployment target. A separate worker reads the same database and handles reminders, notification mail and provider pages. The SQLite path has been exercised locally. PostgreSQL verification is configured in CI.

The master prompt's React/TypeScript and managed authentication preferences were changed to allow a runnable implementation without downloading a second dependency tree. The resulting system uses native browser JavaScript and a local password/session service. Managed SSO remains a deployment decision. No external service is required for local manual capture, tasks or scheduling.

## Relational design

| Boundary | Tables and relationships |
|---|---|
| Identity | institutions, users, memberships, invitations, sessions, challenges, avatars and preferences. Every active user has one institution membership. Registration without an invitation opens an isolated personal workspace. Joining a campus requires a code issued for the verified email. |
| Private records | messages, tasks, calendar and links. Server queries bind the owner to the authenticated user. Task and event source references require an owned message. Parent tasks require the same owner. A unique predecessor prevents repeated task completion from duplicating the next occurrence. |
| Campus content | publications, attachments, interactions and campus_links. Publication audience and review state are checked before reading a document. A unique user/publication key prevents duplicate calendar imports. |
| Connections | oauth_states binds each consent attempt to the provider, user and session. accounts holds encrypted refresh credentials, a provider cursor, lease and retry state. External IDs are unique within the connection. |
| Operations | notifications, mail_jobs, audit, ai_usage and migrations. Uniqueness guards notification occurrences. The worker commits imported records and the next cursor in the same transaction. |

Application roles are constrained membership values. Reusable labels, distinct multi-course enrolments and multiple simultaneous institution memberships would require schema extensions. Private database access belongs to API and worker service accounts. Database tables are never exposed directly to browsers. PDF and avatar bytes are stored in the private database under access checks.

## Implementation sequence and release gates

1. Audit reference and establish architecture. Preserve source archive identity.
2. Verify registration, invitation use, ownership, profile changes, logout and reset before exposing workspace data.
3. Build tasks, calendar, navigation and profile settings. Verify CRUD, source ownership, time normalization and recurrence.
4. Implement publisher roles, review, audiences, documents, discovery and links. Verify staff permissions and isolation.
5. Add inbox capture and reviewable suggestions. Verify the original message survives task creation.
6. Add delegated Google and Microsoft adapters. Verify checkpoint semantics in isolated tests, then connect authorized staging accounts.
7. Add the separate worker, notification preferences, optional email and explicit AI review. Verify retry/replay and fallback paths.
8. Verify desktop/mobile interaction, a PostgreSQL restore, live provider consent, dependency audit and load behavior in staging before institutional rollout.

Functional correctness and privacy take priority over visual refinements. Academic evaluation remains internal.
