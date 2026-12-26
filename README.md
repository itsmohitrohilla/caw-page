# getcaw.com

The early access page for Caw, the Mac app. HTML and CSS in `public/`, scripts in `src/`, plus one Cloudflare Worker
(`src/worker.js`) that saves emails and comments to Supabase and shows them on a private admin page.

## Run it

Put `SUPABASE_DB_URL`, `ADMIN_KEY`, `ADMIN_USER` and `ADMIN_PASSWORD` in `.env` (never committed).

```sh
npm install
npm run db     # creates or updates the caw_ tables, safe to run again
npm run dev    # http://localhost:8787
npm test
```

## The emails

They are in the Supabase table `caw_early_access`. See them, copy them or download a CSV at `/admin/<ADMIN_KEY>`, after
signing in with `ADMIN_USER` and `ADMIN_PASSWORD`. Every other `/admin` address answers "Not found". Changing any of the
three signs everybody out.

Everyone who reserves gets their own code for 50% off (`CAW-XXXXX-XXXXX`), one per email. The page does not show it; it is in
the admin list and CSV. Nothing sends emails or takes payment yet. When Caw is ready, load the CSV into the shop as discount
codes with a limit of one use each, and email everybody their code.

## The comments

Once someone reserves a copy, a form opens and asks for a name and a comment; the plus on the wall opens it too, with an email field (table `caw_comments`), one an hour for each email and each connection (table `caw_limits`). Each one goes straight onto the wall. Under Comments
on the admin page, Hide takes it down and Show puts it back. The page only ever gets the name and the
comment: the 40 newest and up to 40 random others. The admin list and its CSV also have
the email, the time, and whether that person reserved a copy.

## Put it live

1. `npx wrangler login`
2. `npm run deploy`
3. `npx wrangler secret put SUPABASE_DB_URL`, and the same for the three `ADMIN_` values.
4. Add getcaw.com to Cloudflare, change its nameservers at GoDaddy to the ones Cloudflare shows, then add getcaw.com
   under the Worker's Settings > Domains & Routes.

## How the page is made

- `DESIGN.md`: logo, colours, type, words. Read it before changing the look.
- `public/index.html`, `public/style.css`: the page.
- `src/main.js` starts everything. `src/stage.js` rolls the opening film and flies the
  3D crow between the elements marked `data-crow`. `src/letters.js` is the 3D headline; after changing its words or font run
  `python3 scripts/letters.py`. `src/crow.js` is the crow itself, `src/flock.js` its friends in the
  footer.
- `npm run build` bundles `src/` into `public/js/`. `npm run dev` and `npm run deploy` do it for you.
- `blender/crow3d.py` builds the crow. The command is at the top of the file.
- `film/` (demo film for the launch, earlier heroes) and the original logo files stay on the owner's Mac and are not in git.

Fonts are Fredoka and Instrument Sans (OFL, licences in `public/fonts/`).
