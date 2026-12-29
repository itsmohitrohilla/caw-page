# Caw: design language

Caw is one Mac app for the small jobs in your day: hold Space, say it, it is done. Its line is "Productivity app for Mac". The app is not finished: this page is only an announcement, and a demo comes at launch. Its one job is to collect the email of people who want to buy early (50% off, one payment, no subscription, no price shown yet).

Mood: a cheeky, half-asleep crow, black on yellow like the logo tile. Soft, toy-like, funny, very polished. Dial: ENERGY 3 / RHYTHM 3 / MOTION 3.

## Logo
`public/logo.svg` (tile), `public/crow.svg` (bird), `public/caw.svg` (bird and wordmark), traced from the official PNGs. One chubby ink blob, thin wide-open beak, half-shut eye drawn as a yellow outline, wing drawn as one yellow "w" line, two thin legs kicking out to the front. In 3D it is the same shape: smooth super black (#010102) with one soft daylight highlight, never grey, and yellow lines and eye. No feathers, headset, white eye or realistic anatomy. Only the four friends in the footer have other colours: purple #8a4dff, sky #3fb4ff, pink #ff6fb5, yolk.

## Colour
| Token | Value | Use |
|---|---|---|
| `--yolk` | #ffd628 | the brand: the whole hero, logo tile, main button, the group names |
| `--ink` | #22252a | the crow, text on light, buttons on yellow |
| `--night` | #060607 | the email field |
| `--white` | #ffffff | tiles, fields |
Body text on light: ink or #43506a.

## Type
Fredoka (display, 500 to 600, -0.02em; it is the face of the wordmark) and Instrument Sans (body, 400 to 600), both in `public/fonts`. The lines of the film are Outfit (`--film`), like the opening the owner sent; round Fredoka looked wrong on black and white (the owner's call). Never italic headings. Sentence case.

## Shape and motion
Tiles and folders are rounded squares like the logo: radius about 22% on small tiles, 28px on panels, 14px on fields and buttons. Easing `cubic-bezier(.2,.8,.2,1)`; a small overshoot `cubic-bezier(.34,1.56,.64,1)` only for things the crow does. Animate transform, opacity and filter only. Everything must hold still under `prefers-reduced-motion`.

## Words
Short, plain, a little cheeky. No em dashes, no invented numbers, reviews, customers or dates, no "AI powered", "seamless", "effortless". Buttons say what happens.

## Keep it clean
No menu bar. No emoji or stock icons (the 16 feature icons in `public/icons.svg` are our own), no glow or glass, no gradients on things. Flat brand colours, real words, one crow.

## Placement
The hero is a poster: headline across the top, giant crow bottom left, one line and the form bottom right. On phones it is one column with the crow rising from the bottom. The beak never touches words. Below the hero everything sits on one centre line, and the crow stands on the heading. One main action: reserve your copy. Only after that does a second form open, for a comment. The offer is said once, under the form, never again further down.

## Page: short, one idea per part
0. **The film** (`.film`, `src/film.js`): a black and white film that scrolling moves, with "Skip the film" always in the corner. A few swipes are enough, but the first time it never runs faster than a film would (about 3.8 seconds a shot, the owner wants time to look), so a hard swipe cannot jump over it, and the page below waits until it is over. Ten shots rendered by `blender/film.py` and `blender/flight.py`, with scanned real objects and surfaces (Poly Haven, CC0) for realism. They tell one story, a clear line with one small sentence under it (the owner's own words, agreed with their partner on 2026-12-29; the owner found loose lines hard to follow): a campfire with the crow listening (a million years ago, we found fire, and we talked), a hall of sixties tape computers with someone before the light, the crow on their shoulder (we built the computer), a terminal that answers typing mistakes with SYNTAX ERROR (for 60 years, we spoke its language), the first one-button mouse and the crow pecking the button (we learned to click), someone at a desk whose open windows fill the room (we click all day), a city where one window stays lit (we still work late), an hourglass filled with keyboard keys (still pressing keys), a laptop whose screen moves with a voice (what if you could just talk, like around the fire; an old microphone was rejected here), the feathered crow gliding over the keys (meet Caw), and the Space key at sunrise with the crow on top (hold Space and say it). No logo or button bar over the film, and no very big words: the owner had both removed. Lines are capitals, thin first and then heavy in yellow, rising one after the other, each where its picture is empty; upright they stand at the bottom. Phones get their own upright pictures. "Turn sound on" (off by default) adds sounds made in `src/sound.js` and, where the phone can, a buzz; the picture shakes a little at errors, clicks and the Space key. Each scene becomes the next with a change that belongs to it (`src/cuts.js`): through the light of the fire into the lit hall, a screen switching on, a swing aside, windows popping open, back out of the room until it is one window in the city, a turn like the hourglass, voice bars, a swing up with the crow, and one quiet melt before the end. The typewriter, the endless office and the wall of televisions left the story but can still be rendered. The changes follow the scroll both ways and never cut to black. The eye of the crow is the only colour. The yellow opens out of that eye like an old film iris and becomes the page. People who ask for less motion start on the page.
   **Then the opening**: the giant crow bursts up from below and the headline shoots out of its beak, all in about 1.5 s. Rejected: the black screen with one eye.
1. **Hero**: yellow. It holds for 1.5 s after the film and then for a short scroll, never longer (the owner found a longer hold stuck). A mouse wheel glides (Lenis); phones keep their own scrolling. Then the giant crow leans back and ducks straight down out of the page, then pops up small on the next heading. The big crow never crosses words (the owner rejected the flight). The crow opens its beak and the 3D headline flies out letter by letter. Letters lean to the pointer, jump when typed on the keyboard, and shake while Space is held. The crow watches the pointer, and the email field while someone uses it. The field is made like the crow: black with yellow writing. The logo sits centred above the headline. After reserving, the code is not shown on the page (the owner's choice); it is in the admin list and goes out by email. No screenshots, no white card, no sky or hill (all rejected).
2. **All this in one app** (`.more`): the yellow melts into white as you scroll, the giant crow takes off and lands small on the heading. 16 features in four named groups, each with its own icon and one line.
3. **Your voice stays home**: small, even, pale blue and white tiles, the crow asleep on the letters, one line.
4. **The wires** (`.wall`): no big heading. A counter with the real number of people who left a comment (black tiles, yellow rolling digits, "people said Caw") and a yellow plus tile that leads to the comment form, with plenty of air around it, then only the comments (the owner's choice). Small flat crows in the friends' colours ride up and down on three wavy, moving wires from left to right. The ones with a real comment carry a small bubble of their own colour with the name in it; quiet ones fill the gaps. Pointing or tapping stops them, no buttons. Comments go up at once and can be hidden on the admin page. Never made-up ones. The form opens in a yellow dialog right after someone reserves a copy, and asks only for name and comment. The plus opens the same dialog with an email field added.
5. **Footer**: white and tall. Logo left; five crows of one size, the black one follows the pointer, the four coloured friends each walk their own way. One small line at the bottom with Tarkova and the links.

Removed on request, do not bring back: questions section, 50% off section, demo film (parked in `film/demo-section/` for the launch). The blue sky hero is parked in `film/meadow-hero/`.
The black 3D crow is one live object.
