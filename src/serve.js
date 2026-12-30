// Runs src/worker.js on Node with real email: for AWS (aws/handler.js).
import nodemailer from 'nodemailer';
import { createStore } from './store.js';
import worker from './worker.js';
import { createWriter } from './writer.js';

/** Sends through the Gmail account MAIL_USER with its app password. Without both, no emails go out. */
export function mailer({ MAIL_USER: user, google_app_password: pass }) {
  if (!user || !pass) return undefined;
  const post = nodemailer.createTransport({ host: 'smtp.gmail.com', port: 465, secure: true, auth: { user, pass: pass.replace(/\s/g, '') }, connectionTimeout: 6000, greetingTimeout: 6000, socketTimeout: 8000 });
  return (to, letter) => post.sendMail({ from: { name: 'Mohit from Caw', address: user }, to: to.split(',').map((address) => ({ name: '', address: address.trim() })), ...letter });
}

let ready;
export async function serve(request, env) {
  ready ??= { store: createStore(env), mail: mailer(env), write: createWriter(env) };
  try {
    return await worker.fetch(request, { ...env, ...ready });
  } catch (error) {
    console.error('request failed', error);
    return Response.json({ error: 'That did not work. Please try again.' }, { status: 500 });
  }
}
