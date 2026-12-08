# Instagram + Facebook poster (Release Ready)

`post.py` posts `queue.json` at its Pacific times. GitHub runs it every 15 minutes (`.github/workflows/meta.yml`).
Cadence: Instagram 5 a week (Reels Mon/Wed/Fri 12:05, carousels Tue/Thu 19:00) and the Facebook Page 3 a week (the same Reels).
`python3 tools/meta/slots.py <Monday> <weeks>` prints the slots.

- `queue.json`: one entry per post: `id`, `platform` (`ig` or `fb`), `date`, `time` (Pacific), `kind` (`reel`, `carousel`, `image`), `media` (paths from the site root), `caption`. Every caption must contain `#releaseready` and no email address (the check fails otherwise). Facebook captions carry the link before the hashtags; Instagram captions say "link in bio".
- `state.json`: what was posted. The workflow commits it with `[skip ci]`.
- Media: this repo is served by GitHub Pages, so Meta downloads from `https://mtduong8.github.io/release-ready-media/m/<random>/...` (the workflow sets `SITE_BASE`). Reels are MP4; slides are JPEG 1080x1350 under 8 MB, 2 to 10 per carousel. Captions still link to releasereadyhq.com. `robots.txt` disallows /m/.
- A post more than 24 hours overdue is skipped, not posted late. `--only ID --allow-late` forces one.
- Checks: `python3 tools/meta/post.py --check`, `--dry-run --now 2027-01-04T20:00`.
- If a caption is edited in a master file, edit `queue.json` too.

## One-time setup
1. Instagram must be a Professional account linked to the Release Ready Facebook Page.
2. Reuse the Meta app you already made (Development mode, you are admin) or create one: Business type, products Facebook Login and Instagram.
3. Graph API Explorer: User token with `pages_show_list`, `pages_manage_posts`, `pages_read_engagement`, `instagram_basic`, `instagram_content_publish`, `business_management`.
4. Make it long-lived, then read the Release Ready Page token from `GET /me/accounts` (a Page token made from a long-lived user token does not expire).
5. Ids: Page id from `/me/accounts`; Instagram id from `GET /{page-id}?fields=instagram_business_account`.
6. Repo secrets: `META_PAGE_TOKEN`, `META_PAGE_ID`, `META_IG_ID`. Never paste them in chat.
7. Actions tab, "Post to Instagram and Facebook", Run workflow with "verify" ticked: it must print the Page name and the Instagram username. Then test with one spare post using `only`.
