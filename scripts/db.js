import postgres from 'postgres';
const sql = postgres(process.env.SUPABASE_DB_URL, { max: 1, prepare: false });
await sql.file(new URL('../schema.sql', import.meta.url).pathname);
console.log(await sql`select count(*)::int as emails from caw_early_access`);
await sql.end();
