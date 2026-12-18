#!/usr/bin/env node
/**
 * Ensures a valid Styr API key with scope "haushalt" exists in PostgreSQL
 * and matches /data/secrets/discovery_api_key.
 *
 * Hashing and format mirror Styr's app/src/lib/server/api_schluessel.ts:
 *   key    = "styr_" + randomBytes(24).toString("base64url")  (37 chars total)
 *   hash   = sha256(key).digest("hex")
 *   anfang = key.slice(0, 9)
 *   bereich = "haushalt"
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
const SERVICE_USERNAME = 'homeassistant';
const SERVICE_DISPLAY_NAME = 'Home Assistant';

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
			SELECT s.id, s.bereich
			FROM api_schluessel s
			INNER JOIN benutzer b ON b.id = s.benutzer_id
			WHERE s.hash = ${existingHash}
			LIMIT 1
		`;
		if (rows.length > 0 && rows[0].bereich === 'haushalt') {
			console.log(`Discovery API key is active (prefix: ${existingKey.slice(0, 9)}...).`);
			process.exit(0);
		}
		console.log('Stored discovery API key is missing or revoked in database; rotating key.');
	}

	let [serviceUser] = await sql`
		SELECT id
		FROM benutzer
		WHERE benutzername = ${SERVICE_USERNAME}
		  AND passwort_hash IS NULL
		  AND oidc_sub IS NULL
		  AND ha_benutzer_id IS NULL
		ORDER BY angelegt_am ASC
		LIMIT 1
	`;

	if (!serviceUser) {
		[serviceUser] = await sql`
			INSERT INTO benutzer (benutzername, anzeigename)
			VALUES (${SERVICE_USERNAME}, ${SERVICE_DISPLAY_NAME})
			RETURNING id
		`;
	}

	const newKey = `styr_${randomBytes(24).toString('base64url')}`;
	const newHash = sha256(newKey);
	const prefix = newKey.slice(0, 9);

	await sql.begin(async (tx) => {
		await tx`
			DELETE FROM api_schluessel
			WHERE benutzer_id = ${serviceUser.id}
			  AND name = ${KEY_NAME}
		`;
		await tx`
			INSERT INTO api_schluessel (benutzer_id, name, hash, anfang, bereich)
			VALUES (${serviceUser.id}, ${KEY_NAME}, ${newHash}, ${prefix}, 'haushalt')
		`;
	});

	const tmpFile = `${KEY_FILE}.tmp.${process.pid}`;
	writeFileSync(tmpFile, `${newKey}\n`, { mode: 0o600 });
	chmodSync(tmpFile, 0o600);
	renameSync(tmpFile, KEY_FILE);

	console.log(`Generated new discovery API key (prefix: ${prefix}..., scope: haushalt).`);
} finally {
	await sql.end();
}
