// Runs src/worker.js on AWS Lambda, behind Amplify (aws/template.yaml).
import { serve } from '../src/serve.js';

const plain = (value) => { try { return decodeURIComponent(value ?? ''); } catch { return value; } };

export async function handler(event) {
  const { headers: given, rawQueryString, cookies, body, isBase64Encoded, requestContext } = event;
  // The function has an address of its own. Only Amplify knows the secret first part, so nobody can walk around it and pretend to be someone else.
  const door = `/${process.env.DOOR}/`;
  if (!process.env.DOOR || !event.rawPath.startsWith(door)) return { statusCode: 403, body: 'Forbidden' };
  const rawPath = event.rawPath.slice(door.length - 1);
  const headers = new Headers(given);
  headers.set('cf-connecting-ip', (given['cloudfront-viewer-address'] ?? 'local').replace(/:\d+$/, ''));
  if (cookies) headers.set('cookie', cookies.join('; '));
  const { method } = requestContext.http;
  const request = new Request(`https://www.getcaw.com${rawPath}${rawQueryString && `?${rawQueryString}`}`, {
    method, headers, body: ['GET', 'HEAD'].includes(method) ? undefined : Buffer.from(body ?? '', isBase64Encoded ? 'base64' : 'utf8'),
  });
  const place = (name) => plain(given[`cloudfront-viewer-${name}`]);
  request.cf = { city: place('city'), region: place('country-region'), country: place('country'), timezone: place('time-zone') || undefined };
  const response = await serve(request, process.env);
  const set = response.headers.getSetCookie();
  response.headers.delete('set-cookie');
  return { statusCode: response.status, headers: Object.fromEntries(response.headers), cookies: set, body: await response.text() };
}
