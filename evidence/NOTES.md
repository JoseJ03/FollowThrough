# Validation and development notes

The automated checks use only fictional data. The unit and HTTP tests cover the due list and source fields, missing contacts and references, the quote boundary, date changes, draft guardrails, failed AI and failed channels, duplicate outreach, access checks, policy approval, stale concurrent writes, concern resolution, and case closure.

The separate HTTP walkthrough uses a fresh SQLite database and records case O-1042 from intake through closure. It checks approval ordering, draft survival after a simulated Outlook failure, the successful retry, source-linked history, and delegated visibility. One localhost timing sample is included in the command output. It cannot establish a service-level guarantee. The Browser UI walkthrough in the README remains a manual check.

## Development decisions

- The assignment’s shared case record became a local SQLite store. Staff roles and cases are fictional. Real access control, encryption, retailer integrations, and outreach channels are outside the demo.
- The broad order and quote lifecycle uses open, in progress, and closed in the prototype. Closure records a terminal disposition in the history. Escalation creates a worklist flag and a history event. The supervisor’s actual decision belongs to the store process.
- The design separated reliable worklist rules from draft generation. Six labeled examples select among approved outlines. Source fields supply names and dates. There is no free-form text provider.
- The planned duplicate lock became a same-day history check with explicit acknowledgment inside the case write transaction. An optimistic version check protects concurrent updates.

## Material AI assistance

ChatGPT helped turn the existing assignment requirements into implementation slices and generated initial Python, console, tests, and report text. During development, checks led to tightening stale-write handling, keeping a draft pending after an unanswered phone call, and using an intake grace period without inventing a customer-interest date. The prototype was executed with controlled fixture data. This record describes the development performed in the workspace and makes no claim of a student-run review or a stakeholder evaluation of the finished app.

## December 4 revision check
On Windows with Python 3.13.3, 13 of 14 tests passed. The added test exercised an email-only case and a phone-only case, checking each allowed channel and each unavailable channel. The localhost HTTP test and separate HTTP demo encountered WinError 10013 when opening the connection. The earlier 13-test run and sample JSON refer to the original revision. Browser timings and the failed-channel screenshot are pending. ChatGPT helped revise the diagram, report, regression test and verification instructions.
