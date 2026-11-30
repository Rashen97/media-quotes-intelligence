# Source access policy

## BBC News

BBC ingestion currently runs against synthetic fixtures and manually saved HTML
for development checks. Automated collection from BBC News is pending an access
review. The HTTP fetcher is covered by simulated responses and has no scheduled
or command-line entry point.

On 30 November 2026, the automated research tool was denied access to the BBC UK
topic page and the current UK terms page under the BBC's robots rules for that
crawler. That observation applies to that crawler. The rules applicable to this
project's client and the terms for its intended use still need verification.

Before scheduling BBC requests, confirm that the intended acquisition and use
are permitted under the applicable terms or a publisher agreement. Check the
robots rules for the planned client and paths, and document the approved access
method and any rate limits. Evaluate acquisition and permission to publish
quotes separately. Use synthetic fixtures in the repository and keep saved
publisher pages outside version control.

- [BBC UK terms of use](https://www.bbc.co.uk/usingthebbc/terms-of-use)
- [BBC UK robots.txt](https://www.bbc.co.uk/robots.txt)
