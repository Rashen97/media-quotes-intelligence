# Source access policy

## BBC News

BBC ingestion currently runs against synthetic fixtures and manually saved HTML
for development checks. Automated collection from BBC News is pending an access
review. The HTTP fetcher is covered by simulated responses and has no scheduled
or command-line entry point.

On 30 November 2026, we retrieved BBC UK's public robots.txt directly. It blocks
OAI-SearchBot and ChatGPT-User and states the BBC's restrictions on scraping,
crawling, and systematic extraction. We did not send an automated request for
an article. Live BBC ingestion requires an access method that the BBC permits
for this project's intended use.

Before scheduling BBC requests, confirm that the intended acquisition and use
are permitted under the applicable terms or a publisher agreement. Check the
robots rules for the planned client and paths, and document the approved access
method and any rate limits. Evaluate acquisition and permission to publish
quotes separately. Use synthetic fixtures in the repository and keep saved
publisher pages outside version control.

- [BBC UK terms of use](https://www.bbc.co.uk/usingthebbc/terms-of-use)
- [BBC UK robots.txt](https://www.bbc.co.uk/robots.txt)

## Reuters

Reuters parsing and quote verification are tested against synthetic HTML.
Reuters Connect is a candidate for licensed article text. This project has
no Reuters Connect access, so live acquisition is pending.

- [Reuters Connect](https://reutersagency.com/content-delivery-platforms/reuters-connect/)
