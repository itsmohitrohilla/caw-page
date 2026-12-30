# getcaw.com

The early access page for Caw, the Mac app. HTML and CSS in `public/`, scripts in `src/`, plus one small server
(`src/worker.js`) that saves emails and comments and shows them on a private admin page.

## Run it

```sh
npm install
npm run dev    # http://localhost:8787
npm test
```

The preview keeps everything in memory and only prints its emails, so nothing you try there reaches anyone.

## The list

See everyone, copy the emails or download a CSV at `/admin/<ADMIN_KEY>`, after
signing in with `ADMIN_USER` and `ADMIN_PASSWORD`. Every other `/admin` address answers "Not found". Changing any of the
three signs everybody out.

Everyone who joins also gets a code (`CAW-XXXXX-XXXXX`) from the earlier half-price offer. The page does not show it; it is in
the admin list and CSV.

## Early access

The buttons open one form: name, email, country, an optional mobile number and an optional comment (`/api/early-access`, `/api/comments`).
Right after it comes the $14 card with "Pay now" (`/api/pay`, Razorpay, table `caw-orders`). Paying is optional. A payment counts once its
signature is checked, from the page (`/api/paid`) or from Razorpay itself (`/api/razorpay`, event `order.paid`). People who paid get the
app one month before the public launch. There is no limit on how many can pay; the 100 on the page is a goal, and the page says so. Payments need `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET`.

## The emails

`src/mails.js` holds the words of the automatic emails: one after someone's first comment, one after a payment. Both invite to the
test in the Discord community (`DISCORD_URL`; without it they say the invite will follow). Every payment is also mailed to the addresses in
`PAID_EMAILS` (with commas between them). They go out through
the Gmail account `MAIL_USER` with `google_app_password`; without both, none are sent. With `MAIL_MODEL` set (a Claude
model on Amazon Bedrock, such as `global.anthropic.claude-opus-5-6`) a model writes the personal part of each email from the comment; the
facts always come from `src/mails.js`, which also holds the words for when the model is off or fails. Before you turn it on, say so in
`public/privacy.html` and read a few real samples. Gmail stops at about 500 a day.

## The comments

A comment comes with the early access form, or alone from the plus on the wall (table `caw-comments`), one an hour for each email and each connection (table `caw-limits`). Each one goes straight onto the wall. Under Comments
on the admin page, Hide takes it down and Show puts it back. The page only ever gets the name and the
comment: the 40 newest and up to 40 random others. The admin list and its CSV also have
the email, the time, and whether that person reserved a copy.

## The visits

The page counts every time it is opened (table `caw-visits`): when, for how long, how far down, place, device, language and where
from. `/admin/<ADMIN_KEY>?visits` shows totals, daily, weekly and monthly charts, and a CSV. Known bots are left out. A visitor is a
scrambled connection and browser, so two people sharing both count as one, and one person on two devices as two.

Every public page also carries the Google tag `GTM-PCJ5M9NK` (Google Analytics); a new page needs it too, and `public/privacy.html` tells people about it. The admin page does not have it.

## Put it live

`npm run deploy` builds and puts it on AWS in Mumbai, with everything in `aws/template.yaml`: Amplify for the files, one Lambda
(`aws/handler.js`) for `/api` and `/admin`, DynamoDB for the lists. It prints the address. Nothing runs while nobody visits; the cost is
mostly the film, about 12 MB for a full visit. Deleting the stack keeps the lists.

It reads `.env` (never committed): `AWS_access_key_id`, `AWS_secret_access_key`, `ADMIN_KEY`, `ADMIN_USER`, `ADMIN_PASSWORD`, `MAIL_USER`,
`google_app_password`, `PAID_EMAILS`, `DISCORD_URL`, `MAIL_MODEL`, `LIVE_API_KEY`, `LIVE_KEY_SECRET` (Razorpay's live keys) and `RAZORPAY_WEBHOOK_SECRET`. Without the live keys, "Pay now" says it is not open yet. `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` are the test keys, for `npm run dev`.
After changing one, or `aws/template.yaml`, deploy again from this Mac.

A push to `main` also goes live by itself: GitHub (`.github/workflows/live.yml`) runs the tests, then the same script. It signs in with a
small AWS role (its address is the repository variable `AWS_ROLE`), so GitHub holds no keys, and it only sends the page and the code.

The domain is at GoDaddy. Until AWS can take the name, getcaw.com and www.getcaw.com forward to the Amplify address; the plan is `www` on Amplify and getcaw.com forwarding to it.

## How the page is made

- `DESIGN.md`: logo, colours, type, words. Read it before changing the look.
- `public/index.html`, `public/style.css`: the page.
- `src/main.js` starts everything. `src/stage.js` plays the opening and shows the
  3D crow on the elements marked `data-crow`. `src/letters.js` is the 3D headline; after changing its words or font run
  `python3 scripts/letters.py`. `src/crow.js` is the crow itself, `src/flock.js` its friends in the
  footer.
- `npm run build` bundles `src/` into `public/js/`. `npm run dev` and `npm run deploy` do it for you.
- `blender/crow3d.py` builds the crow. The command is at the top of the file.
- `src/film.js` is the black and white film before the page, `src/cuts.js` the changes between its scenes. `blender/film.py` (and `blender/flight.py` for the crow over the keys) renders its pictures into `film/reel`
  (command at the top of the file, 32 pictures for the fire, the hourglass and the Space key: `0-31 32`, all 63 for the others: `0-62 63`; for phones the same again at `720x1280` into `film/reel/tall`; `python3 blender/scans.py` first fetches the scanned objects), then `scripts/reel.sh` makes the web versions in `public/reel`.
- `film/` (demo film for the launch, earlier heroes) and the original logo files stay on the owner's Mac and are not in git.

Fonts are Fredoka, Instrument Sans and Outfit (OFL, licences in `public/fonts/`).
