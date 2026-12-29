# getcaw.com

The early access page for Caw, the Mac app. HTML and CSS in `public/`, scripts in `src/`, plus one small server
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

## The visits

The page counts every time it is opened (table `caw_visits`): when, for how long, how far down, place, device, language and where
from. `/admin/<ADMIN_KEY>?visits` shows totals, daily, weekly and monthly charts, and a CSV. Known bots are left out. A visitor is a
scrambled connection and browser, so two people sharing both count as one, and one person on two devices as two.

## Put it live

getcaw.com is the Vercel project `caw-page`. `npx vercel login` once, then `npx vercel deploy --prod`. The four values from `.env` are
in the project's Environment Variables. `vercel.json` sends `/api` and `/admin` to `api/index.js`, which runs the same
`src/worker.js` as the local preview, in Sydney next to the database.

## How the page is made

- `DESIGN.md`: logo, colours, type, words. Read it before changing the look.
- `public/index.html`, `public/style.css`: the page.
- `src/main.js` starts everything. `src/stage.js` plays the opening and shows the
  3D crow on the elements marked `data-crow`. `src/letters.js` is the 3D headline; after changing its words or font run
  `python3 scripts/letters.py`. `src/crow.js` is the crow itself, `src/flock.js` its friends in the
  footer.
- `npm run build` bundles `src/` into `public/js/`. `npm run dev` and Vercel do it for you.
- `blender/crow3d.py` builds the crow. The command is at the top of the file.
- `src/film.js` is the black and white film before the page, `src/cuts.js` the changes between its scenes. `blender/film.py` (and `blender/flight.py` for the crow over the keys) renders its pictures into `film/reel`
  (command at the top of the file, 32 pictures for the fire, the hourglass and the Space key: `0-31 32`, all 63 for the others: `0-62 63`; for phones the same again at `720x1280` into `film/reel/tall`; `python3 blender/scans.py` first fetches the scanned objects), then `scripts/reel.sh` makes the web versions in `public/reel`.
- `film/` (demo film for the launch, earlier heroes) and the original logo files stay on the owner's Mac and are not in git.

Fonts are Fredoka, Instrument Sans and Outfit (OFL, licences in `public/fonts/`).
