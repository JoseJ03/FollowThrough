# FollowThrough

FollowThrough gives appliance sales advisors a shared worklist for open orders and quotes. It surfaces cases that need attention, including quotes with missing contact information, and gives supervisors a way to arrange coverage. An advisor can review a locally drafted email or call script, then record simulated outreach and its outcome.

## Run locally

**GitHub repository:** https://github.com/JoseJ03/FollowThrough

After publication, choose **Code → HTTPS** on the repository page, copy its URL, and run `git clone <copied-url>` in Git Bash. Open the cloned folder in your terminal. For a downloaded ZIP, extract it and open the folder containing `app.py`.

Requires Python 3.10 or newer and a web browser. Git is required to clone the repository. There are no third-party Python packages, API keys, or cloud services.

```bash
python app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Run commands from the project folder. In Windows Git Bash, use `py -3` in place of `python` if needed. Press Ctrl+C to stop. The first run creates a local SQLite database and five fictional cases. For a fresh repeatable demo, choose a new filename, for example `python app.py --db demo-fresh.sqlite3`. Use `--port 8001` if port 8000 is busy.

## Walk through the prototype

| Step | What to do | Expected behavior |
| --- | --- | --- |
| 1 | As Alex, open **Taylor · Q-2051**. | The quote appears in Needs attention even with no email or phone. The detail shows the case ID and promotion date. Drafting and outreach are unavailable until contact is captured. |
| 2 | As Alex, open **Jordan · O-1042** and generate an Outlook draft. | A candidate appears with the case’s current delivery date. You can edit or discard it. The history has a draft event and no outreach event. |
| 3 | Log simulated draft outreach with **Channel failed** and a note. | The failure appears in case history. The draft stays pending. |
| 4 | Edit the draft, select **Reached**, acknowledge the repeat warning, and check **Customer confirmed the current delivery date**. Log the simulated outreach. | The draft shows **sent**, representing the advisor’s logged simulation. The case leaves Needs attention when no other flags apply. |
| 5 | With Jordan still selected, open **Close case**, enter a reason, and record the disposition. Export case history. | The export contains intake, draft, failed attempt, successful attempt, and closure. Switch to **All visible cases** to find closed cases. |
| 6 | Switch to Morgan and give Sam coverage for Alex. Then select Sam. | Sam can now see Taylor’s quote. Switch back to Morgan and end coverage to revoke access. |
| 7 | As Alex, switch to **All visible cases** and compare Avery and Riley. | Avery is still registered but has no recapture flag. Riley stays on the worklist because the advisor recorded a purchase timeframe. |

## Architecture

![How case data reaches the worklist and drafting module, and how the advisor's action returns to history](docs/architecture.png)

The missing-contact flag appears only when both email and phone are blank. With one contact method on file, the advisor can draft and log outreach through that method. A case can still be due for another reason, such as an active promotion.

- The browser calls a loopback HTTP server using explicit demo roles.
- `workflow.py` owns intake, deterministic rules, coverage, case transitions, and a SQLite record with append-only case history. Writes and the corresponding history event commit together. A version check rejects stale edits.
- `drafting.py` uses weighted nearest-neighbor classification over six fictional labeled examples. It chooses a message outline from case-type and context flags. The renderer adds only the selected case’s name and eligible dates. It performs no external calls. Its style and generalization are intentionally limited.
- The advisor console controls draft review and logging. Morgan can view cases, grant coverage, and approve a versioned order lead-time change. The browser refreshes the worklist every minute, and the server recalculates flags when asked.

## Test and evaluate

```bash
python -m unittest discover -s tests -v
python evidence/run_demo.py
```

The second command runs a fresh localhost demonstration through the HTTP API and writes the observed history to standard output. Compare it with [the sample case history](evidence/case-1-history.json). Times and seeded calendar dates vary by run. [Validation and AI development notes](evidence/NOTES.md) map the demonstration to the assignment.

## Prototype limits

Use the [browser validation worksheet](evidence/browser-check.md) to record a fresh-clone run, shift-start timings and the failed-outreach screen. See the [solution design report](docs/FollowThrough_Revised_Report.pdf) for the stakeholder evidence and design decisions.

The role switch is a demo interface. SQLite uses local storage and the loopback server uses HTTP. Use the fictional seed records and fictional inputs only. The prototype has no retailer order feed, Outlook or telephone integration, secure identity service, production encryption, or live performance study. A **sent** record reflects a named advisor’s simulated confirmation. A recent quote-interest flag means fewer than 14 elapsed days. An open quote without a promotion or known interest uses intake as the start of a 14-day grace period.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [LICENSE](LICENSE).
