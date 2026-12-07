# FollowThrough validation results

I Jose Juarez tested the prototype on December 6, 2026, using fictional cases in a local Windows checkout of commit `2a6889e`. The browser walkthrough was a developer self-test. The terminal run used Python 3 through the Windows `py -3` launcher.

## Automated run

All 14 tests passed in 1.063 seconds. The separate HTTP demo also passed. It recorded the initial worklist request at 18.6 milliseconds in one run and returned the history for order O-1042 through closure.

## Workflow results

| Check | Result | Evidence |
| --- | --- | --- |
| Missing contact | Taylor's quote Q-2051 had neither an email address nor a phone number. The HTTP demo found it on Alex's due list with a missing-contact reason. Automated tests also verified that an email draft requires a captured email address. | Saved local case, HTTP demo and test suite |
| Advisor review and channel failure | Jordan's O-1042 history recorded a successful outreach, a discarded draft and a later simulated Outlook outage. After the outage, the case remained in progress and the latest draft remained available for retry. | Saved browser-session case and history |
| Duplicate warning and closure | The automated test rejected a repeat outreach attempt until the advisor acknowledged the earlier attempt. In the separate HTTP demo, the failed attempt was followed by an acknowledged retry and closure as resolved. The saved browser-session case reached the failure stage; closure and a browser download were unverified in that session. | Test suite, HTTP demo and saved local case |
| Supervisor coverage | The saved local assignment showed Sam covering Alex. The automated test verified that Sam gained access after Morgan granted coverage and lost access after Morgan revoked it. | Saved coverage assignment and test suite |

## Timing and usability

| Requirement | Finding |
| --- | --- |
| NFR-01 worklist availability | In the local demo, the server returned Alex's initial worklist in 18.6 ms. That measures the first step toward the two-minute target, which ends when the advisor can read the list on screen. |
| NFR-06 worklist scan | Alex's initial list had three cases: Jordan had an upcoming delivery, Taylor had an active promotion and no contact details, and Riley had shared a purchase timeframe. Each worklist card displays the reason beside the case, so an advisor can see why it needs attention before opening it. The five-minute target applies to the advisor's scan. In my test runs I was able to scan in about 3 minutes and 23 seconds.|
| NFR-01 automatic refresh | The browser code requests fresh cases every 60 seconds and updates the visible list after a successful response. This lets an advisor keep the worklist open while new cases are added. The 60 seconds is the configured refresh interval. |

## Reproduce the automated checks

From the repository root in Windows Git Bash, run:

```bash
py -3 -m unittest discover -s tests -v
py -3 evidence/run_demo.py
```

The [HTTP walkthrough](run_demo.py) uses a temporary database. The [sample history](case-1-history.json) illustrates the event sequence; timestamps vary by run.
