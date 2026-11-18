/**
 * Vérificateur local du mot de passe (PBKDF2-SHA256 via WebCrypto) pour le déverrouillage hors ligne.
 * Seuls le sel, le hash et le nombre d'itérations sont stockés : jamais le mot de passe.
 */

export const MIN_ITERATIONS = 100_000;
const MAX_ITERATIONS = 5_000_000;
const TARGET_MS = 650; // viser ~500–800 ms sur le téléphone

function toB64(bytes: Uint8Array): string {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s);
}

function fromB64(b64: string): Uint8Array<ArrayBuffer> {
  const s = atob(b64);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

async function pbkdf2(password: string, salt: Uint8Array<ArrayBuffer>, iterations: number): Promise<Uint8Array> {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations }, key, 256);
  return new Uint8Array(bits);
}

/** Mesure la vitesse de l'appareil et renvoie un nombre d'itérations visant ~650 ms (min 100 000). */
export async function calibrateIterations(targetMs = TARGET_MS): Promise<number> {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  await pbkdf2("calibration", salt, 1_000); // échauffement
  const probe = 50_000;
  const t0 = performance.now();
  await pbkdf2("calibration", salt, probe);
  const elapsed = Math.max(1, performance.now() - t0);
  const n = Math.round((probe * targetMs) / elapsed);
  return Math.min(MAX_ITERATIONS, Math.max(MIN_ITERATIONS, n));
}

export interface PasswordVerifier {
  pwSalt: string;
  pwHash: string;
  pwIterations: number;
}

export async function createVerifier(password: string, iterations?: number): Promise<PasswordVerifier> {
  const pwIterations = iterations ?? (await calibrateIterations());
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const hash = await pbkdf2(password, salt, pwIterations);
  return { pwSalt: toB64(salt), pwHash: toB64(hash), pwIterations };
}

/** Comparaison en temps constant du hash recalculé. Aucun appel réseau. */
export async function checkPassword(password: string, v: PasswordVerifier): Promise<boolean> {
  const expected = fromB64(v.pwHash);
  const actual = await pbkdf2(password, fromB64(v.pwSalt), v.pwIterations);
  if (expected.length !== actual.length) return false;
  let diff = 0;
  for (let i = 0; i < expected.length; i++) diff |= expected[i] ^ actual[i];
  return diff === 0;
}
