# Browser validation

Run from a fresh clone, using fictional records. Record the date, commit (`git rev-parse --short HEAD`), Python version, browser and tester. Identify whether the scan was a developer self-test or an advisor walkthrough.

Run `python -m unittest discover -s tests -v` (14 tests), then `python evidence/run_demo.py`. Save the actual results. Start `python app.py --db submission-check.sqlite3` using a previously unused database filename. Open http://127.0.0.1:8000. In Windows Git Bash, `py -3` can replace `python`.

| Check | Action and expected result | Observed result |
| --- | --- | --- |
| NFR-01 availability | Start a timer when opening the app as Alex. Stop when the due list can be read. Target is within two minutes. The demo role selector represents shift entry. | Pending |
| NFR-06 scan | From the visible worklist, name each due customer, reason and due status. Record time and any item requiring a detail lookup. Target is under five minutes, without additional lookup. | Pending |
| Missing contact | Open Taylor Q-2051. Both contact fields are empty. Confirm the quote stays visible and both outreach channels are unavailable. | Pending |
| Advisor review and failure | Generate and edit an Outlook draft on Jordan O-1042. Log Channel failed with a fictional note. Expand Case history and capture the pending draft status and failure event together. | Pending |
| Duplicate warning and closure | Try Reached without acknowledging the earlier attempt. Confirm the warning. Acknowledge, confirm the delivery date, log the retry and close the case. Find it in All visible cases and export JSON. | Pending |
| Coverage | As Sam check that Taylor is absent. As Morgan grant Sam coverage for Alex, check as Sam, then revoke as Morgan and check again as Sam. Expect hidden, visible, hidden. | Pending |
| NFR-01 refresh | Keep Alex's list open. In a second window as Alex register a fictional quote with no contact. Time its appearance in the first list without manual reload. The refresh timer is 60 seconds; the baseline allows four hours. | Pending |

Save the screenshot as `evidence/browser-failure.png`. Add its caption and observed timings to the editable report. A single API request time measures server response only. If a check fails, record the observed behavior and rerun it after any fix.
