// The emails Caw sends by itself. The words live here; src/serve.js does the sending.
const safe = (value) => value.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// Anyone can type any name next to someone else's email, so only a plain name is ever repeated: no links, no messages.
const hello = (name) => (/^[\p{L}\p{M}' -]{1,40}$/u.test(name ?? '') ? `Hi ${name},` : 'Hi,');

// Plain on purpose: it should look like a person wrote it, not like a newsletter.
const letter = (subject, all, support) => ({
  subject,
  text: `${[...all, ...(support ? [`Mohit Rohilla\nFounder of Caw\n${support}\ngetcaw.com`] : [])].join('\n\n')}\n`,
  html: `<!doctype html><html lang="en"><body style="font:16px/1.6 -apple-system,Segoe UI,Helvetica,Arial,sans-serif">
<div style="max-width:560px">
${all.map((line) => `<p style="margin:0 0 16px">${safe(line).replace(/https:\/\/\S+/g, '<a href="$&">$&</a>')}</p>`).join('\n')}
${support ? `<p style="margin:0"><b>Mohit Rohilla</b><br>Founder of Caw<br><a href="mailto:${safe(support)}">${safe(support)}</a><br><a href="https://www.getcaw.com">getcaw.com</a></p>` : ''}
</div></body></html>`,
});

const REACH = "Need help, or just want to say hi? Reply here or write to me at the address below. I read every email myself.";

// discord is the invite link. Without one people are told that the invitation follows.
const community = (discord) => (discord
  ? [`We're also on Discord, where you can talk to us while we build. Come and say hi: ${discord}`]
  : ["We're opening a Discord community too, where you can talk to us while we build. We'll email you the invite."]);

// written is the personal part from src/writer.js. Without it the words here go out.
export const commented = ({ name, discord, written, support }) => letter('Thanks for your comment', [
  hello(name),
  ...(written ?? [
    "Thanks for telling us what you want from Caw. We're still building it, so comments like yours help us decide what to work on next.",
    "We want Caw to be the best app in the world, and we won't get there by guessing what people need.",
    "So here's a question, if you have a minute. What's the one thing on your Mac you're tired of doing by hand?",
  ]),
  ...community(discord),
  REACH,
  'Talk soon,',
], support);

export const bought = ({ name, payment, discord, written, support }) => letter("You're in. Caw is yours for life", [
  hello(name),
  ...(written ?? ["Thank you. You just paid for an app that isn't finished yet, and we don't take that lightly."]),
  "You're one of the first 100 people behind Caw. Your $14 goes into building it. In return Caw is yours for life, with every update and our support, and there's nothing more to pay. At launch it will cost $59.",
  "We're still working on the app. You'll get your copy at this address one month before the public launch.",
  ...community(discord),
  'One thing we would love to know: what should Caw do for you first?',
  REACH,
  `Your payment number is ${payment}.`,
  'Thanks again,',
], support);

/** For the owners, at every new payment. */
export const sold = ({ name, email, country, phone, payment }) => letter('New paid user: $14', [
  'Someone just bought Caw for life.',
  `Name: ${name ?? 'not given'}`,
  `Email: ${email}`,
  `Country: ${country ?? 'not given'}`,
  `Mobile: ${phone ?? 'not given'}`,
  `Payment number: ${payment}`,
]);
