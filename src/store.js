// Everything the page saves, in DynamoDB on AWS (tables in aws/template.yaml). src/store.memory.js does the same for the preview and the tests.
import { DynamoDBClient } from '@aws-sdk/client-dynamodb';
import { DynamoDBDocumentClient, GetCommand, PutCommand, ScanCommand, UpdateCommand } from '@aws-sdk/lib-dynamodb';

// CAW-XXXXX-XXXXX: the personal code everyone on the list has had since the first offer.
export const newCode = () => `CAW-${crypto.randomUUID().slice(0, 5)}-${crypto.randomUUID().slice(0, 5)}`.toUpperCase();
export const newestFirst = (a, b) => (a.created_at < b.created_at ? 1 : -1);

const db = DynamoDBDocumentClient.from(new DynamoDBClient({}), { marshallOptions: { removeUndefinedValues: true } });

export function createStore({ TABLES = 'caw' } = {}) {
  const table = (name) => `${TABLES}-${name}`;
  /** Changes one row, or makes it. fill only sets what is still empty, set always. Gives back the whole row, or null if the condition does not hold. */
  async function change(name, Key, { set = {}, fill = {}, only, values = {} }) {
    const given = (all) => Object.entries(all).filter(([, value]) => value !== null && value !== undefined);
    const parts = [...given(set).map(([key]) => `#${key} = :${key}`), ...given(fill).map(([key]) => `#${key} = if_not_exists(#${key}, :${key})`)];
    const all = [...given(set), ...given(fill)];
    try {
      const { Attributes } = await db.send(new UpdateCommand({
        TableName: table(name), Key, ReturnValues: 'ALL_NEW', ConditionExpression: only, UpdateExpression: `SET ${parts.join(', ')}`,
        ExpressionAttributeNames: Object.fromEntries(all.map(([key]) => [`#${key}`, key])),
        ExpressionAttributeValues: { ...Object.fromEntries(all.map(([key, value]) => [`:${key}`, value])), ...values },
      }));
      return Attributes;
    } catch (error) {
      if (error.name === 'ConditionalCheckFailedException') return null;
      throw error;
    }
  }
  // shortcut: lists read the whole table; add an index by date past some ten thousand rows.
  async function list(name) {
    const rows = [];
    let from;
    do {
      const { Items, LastEvaluatedKey } = await db.send(new ScanCommand({ TableName: table(name), ExclusiveStartKey: from }));
      rows.push(...Items);
      from = LastEvaluatedKey;
    } while (from);
    return rows.sort(newestFirst);
  }
  const now = () => new Date().toISOString();

  return {
    /** Allows something `most` times in so many seconds. True while there is room. */
    async take(id, most, seconds) {
      const time = Math.floor(Date.now() / 1000);
      const first = await change('limits', { id }, { set: { hits: 1, until: time + seconds }, only: 'attribute_not_exists(id) or #until <= :time', values: { ':time': time } });
      if (first) return true;
      try {
        await db.send(new UpdateCommand({
          TableName: table('limits'), Key: { id }, UpdateExpression: 'ADD hits :one', ConditionExpression: 'hits < :most',
          ExpressionAttributeValues: { ':one': 1, ':most': most },
        }));
        return true;
      } catch (error) {
        if (error.name === 'ConditionalCheckFailedException') return false;
        throw error;
      }
    },
    join: ({ email, ...fill }) => change('people', { email }, { fill: { created_at: now(), code: newCode(), ...fill } }),
    person: async (email) => (await db.send(new GetCommand({ TableName: table('people'), Key: { email } }))).Item,
    people: () => list('people'),
    comment: (item) => db.send(new PutCommand({ TableName: table('comments'), Item: { id: crypto.randomUUID(), created_at: now(), shown: true, ...item } })),
    comments: () => list('comments'),
    show: (id, shown) => change('comments', { id }, { set: { shown }, only: 'attribute_exists(id)' }),
    // A visit only ever grows, so a message that arrives late is left out.
    visit: ({ id, seconds, depth, ...fill }) => change('visits', { id }, { set: { seconds, depth }, fill: { created_at: now(), ...fill }, only: 'attribute_not_exists(id) or (#seconds <= :seconds and #depth <= :depth)' }),
    visits: () => list('visits'),
    order: (item) => db.send(new PutCommand({ TableName: table('orders'), Item: { created_at: now(), ...item }, ConditionExpression: 'attribute_not_exists(id)' })),
    /** Marks an order and its person as paid. Null if there is no such order. */
    async pay(id, payment) {
      const order = await change('orders', { id }, { fill: { payment, paid_at: now() }, only: 'attribute_exists(id)' });
      if (order) await change('people', { email: order.email }, { fill: { created_at: now(), code: newCode(), payment: order.payment } });
      return order;
    },
    /** True for the one caller who may send the emails of an order. again gives the turn back. */
    thank: async (id) => Boolean(await change('orders', { id }, { set: { thanked_at: now() }, only: 'attribute_not_exists(#thanked_at)' })),
    again: (id) => db.send(new UpdateCommand({ TableName: table('orders'), Key: { id }, UpdateExpression: 'REMOVE thanked_at' })),
  };
}
