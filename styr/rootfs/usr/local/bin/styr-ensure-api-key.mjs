#!/usr/bin/env node
/**
 * Ensures a valid Styr system API key with scope "haushalt" exists in PostgreSQL
 * and matches /data/secrets/discovery_api_key.
 *
 * Hashing and format mirror Styr's app/src/lib/server/api_schluessel.ts:
 *   key     = "styr_" + randomBytes(24).toString("base64url")  (37 chars total)
 *   hash    = sha256(key).digest("hex")
 *   anfang  = key.slice(0, 9)
 *   bereich = "haushalt"
 *   system  = true, benutzer_id = NULL (no user row, does not block first-account setup)
 *
 * If the stored key is missing, malformed, or revoked in the database, a new key
 * is generated, stored in PostgreSQL, and written atomically to /data/secrets/discovery_api_key.
 */
import { createHash, randomBytes } from 'node:crypto';
import { chmodSync, existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const KEY_FILE = process.env.STYR_DISCOVERY_KEY_FILE || '/data/secrets/discovery_api_key';
const KEY_PATTERN = /^styr_[A-Za-z0-9_-]{32}$/;
const KEY_NAME = 'Home Assistant (App)';

const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) {
	console.error('styr-ensure-api-key: DATABASE_URL is not set.');
	process.exit(1);
}

const pkg = JSON.parse(readFileSync('/app/node_modules/postgres/package.json', 'utf8'));
const entry =
	typeof pkg.exports === 'string'
		? pkg.exports
		: (pkg.exports?.['.']?.import ?? pkg.exports?.['.']?.default ?? pkg.module ?? pkg.main ?? 'src/index.js');
const { default: postgres } = await import(pathToFileURL(join('/app/node_modules/postgres', entry)).href);

const sha256 = (value) => createHash('sha256').update(value).digest('hex');

const sql = postgres(databaseUrl, { max: 1, onnotice: () => {} });

try {
	let existingKey = null;
	if (existsSync(KEY_FILE)) {
		const raw = readFileSync(KEY_FILE, 'utf8').trim();
		if (KEY_PATTERN.test(raw)) {
			existingKey = raw;
		}
	}

	if (existingKey) {
		const existingHash = sha256(existingKey);
		const rows = await sql`
			SELECT id, bereich
			FROM api_schluessel
			WHERE hash = ${existingHash}
			  AND system = true
			LIMIT 1
		`;
		if (rows.length > 0 && rows[0].bereich === 'haushalt') {
			console.log('Discovery system API key is active.');
			process.exit(0);
		}
		console.log('Stored discovery API key is missing or revoked in database; rotating key.');
	}

	const newKey = `styr_${randomBytes(24).toString('base64url')}`;
	const newHash = sha256(newKey);
	const prefix = newKey.slice(0, 9);

	await sql.begin(async (tx) => {
		await tx`
			DELETE FROM api_schluessel
			WHERE system = true
			  AND benutzer_id IS NULL
			  AND name = ${KEY_NAME}
		`;
		await tx`
			INSERT INTO api_schluessel (benutzer_id, system, name, hash, anfang, bereich)
			VALUES (NULL, true, ${KEY_NAME}, ${newHash}, ${prefix}, 'haushalt')
		`;
		// Older app images have no grants column. Existing keys keep their grants.
		const columns = await tx`
			SELECT 1 FROM information_schema.columns
			WHERE table_schema = current_schema() AND table_name = 'api_schluessel' AND column_name = 'freigaben'
		`;
		if (columns.length) {
			await tx`
				UPDATE api_schluessel SET freigaben = '{}'::jsonb
				WHERE hash = ${newHash}
			`;
		}
	});

	const tmpFile = `${KEY_FILE}.tmp.${process.pid}`;
	writeFileSync(tmpFile, `${newKey}\n`, { mode: 0o600 });
	chmodSync(tmpFile, 0o600);
	renameSync(tmpFile, KEY_FILE);

	console.log('Generated new discovery system API key.');
} finally {
	await sql.end();
}
