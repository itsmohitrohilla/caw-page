# getcaw.com

The early access page for Caw, the Mac app. Plain HTML, CSS and JS in `public/`, plus one Cloudflare Worker
(`src/worker.js`) that saves emails to a D1 database.

## Run it

```sh
npm install
npm run dev    # http://localhost:8787
npm test
```

## Put it live

1. `npx wrangler login`
2. `npx wrangler d1 create caw-page`, then paste the printed id into `database_id` in `wrangler.jsonc`.
3. `npm run deploy`
4. Add getcaw.com to Cloudflare, change its nameservers at GoDaddy to the ones Cloudflare shows, then add getcaw.com
   under the Worker's Settings > Domains & Routes.

`npm run emails` lists everyone who signed up.

## The film

`film/crow.py` builds the crow, the keyboard and the flight in Blender 5.3 and renders 200 frames. The page shows them as
you scroll. There are two cuts: `public/film/wide` (1600x900) and `public/film/tall` (720x1280, for phones).

```sh
Blender -b --factory-startup -P film/crow.py -- /tmp/wide 1600 900 1-200
cwebp -m 6 -q 62 /tmp/wide/001.png -o public/film/wide/001.webp   # and so on for every frame
```

## Change the logo

The drawn crow in the header is a placeholder. Replace the `crow-sit` symbol at the top of `public/index.html` and
`public/crow.svg`.
