# Northstar verification record

The captures are real Chrome sessions using the local production frontend for the final replay and the earlier local browser audit for specific approvals and reversal. All participant names and project content are synthetic.

- Authenticated the Northstar freelancer and two client identities in independent browser contexts. Connected both clients to the same project with distinct memberships.
- Project reviewer could see the permitted brief and progress. Questions, task details and private estimates were absent. Cross-connection access returned HTTP 404, approval returned HTTP 403, and a wrong project password returned HTTP 401.
- Required-provider Northstar intake, brief and initial plan settled in 43 seconds. Confirmed model stages are listed in provider-stages.tsv.
- Reviewed a real client suggestion in the browser. A client budget answer returned HTTP 201. The earlier full lifecycle replay confirmed an INR 10,000 cap, INR 22,000 estimate, INR 12,000 gap, synchronized brief and implementation plan, one approval, and successful reversal of a pending client amendment.
- The freelancer completed an implementation task through the authenticated planner API. The client projection advanced from 33% to 44%, then the updated freelancer planner and client progress view were captured.
- Captured group chat, group activity, individual permissions, personal history and restricted-viewer workspace.
- Authentication rate limits and browser harness method/shape mismatches were observed during retries. The final evidence uses successful requests and settled screens, with no authorization bypass.
