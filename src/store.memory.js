// The same as src/store.js, but in memory and gone when it stops: for the local preview and the tests.
import { newCode, newestFirst } from './store.js';

export function memoryStore() {
  const [people, comments, visits, orders, limits] = Array.from({ length: 5 }, () => new Map());
  let last = 0;
  const now = () => new Date(last = Math.max(last + 1, Date.now())).toISOString();
  const list = (map) => [...map.values()].sort(newestFirst);
  const fill = (row, more) => { for (const [key, value] of Object.entries(more)) if (value != null) row[key] ??= value; return row; };
  const join = async ({ email, ...more }) => {
    if (!people.has(email)) people.set(email, { email, created_at: now(), code: newCode() });
    return fill(people.get(email), more);
  };
  return {
    async take(id, most, seconds) {
      const row = limits.get(id);
      if (!row || row.until <= Date.now()) { limits.set(id, { hits: 1, until: Date.now() + seconds * 1000 }); return true; }
      if (row.hits >= most) return false;
      row.hits += 1;
      return true;
    },
    join,
    person: async (email) => people.get(email),
    people: async () => list(people),
    comment: async (item) => { const id = crypto.randomUUID(); comments.set(id, { id, created_at: now(), shown: true, ...item }); },
    comments: async () => list(comments),
    show: async (id, shown) => (comments.has(id) ? Object.assign(comments.get(id), { shown }) : null),
    async visit({ id, seconds, depth, ...more }) {
      const row = visits.get(id) ?? { id, created_at: now(), seconds: 0, depth: 1 };
      if (row.seconds > seconds || row.depth > depth) return null;
      visits.set(id, fill(Object.assign(row, { seconds, depth }), more));
      return row;
    },
    visits: async () => list(visits),
    order: async (item) => { orders.set(item.id, { created_at: now(), ...item }); },
    async pay(id, payment) {
      const order = orders.get(id);
      if (!order) return null;
      fill(order, { payment, paid_at: now() });
      await join({ email: order.email, payment: order.payment });
      return order;
    },
    thank: async (id) => { if (orders.get(id).thanked_at) return false; orders.get(id).thanked_at = now(); return true; },
    again: async (id) => { delete orders.get(id).thanked_at; },
  };
}
