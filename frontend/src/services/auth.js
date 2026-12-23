/**
 * Client-side prototype authentication service using browser localStorage
 * and Web Crypto SHA-256 salted password hashing.
 *
 * Keeps backend API contracts (GET /health, POST /api/v1/analyze, GET /api/v1/history)
 * completely unchanged. For production deployments, replace with server-side auth.
 */

const USERS_KEY = 'bankguard_users_v1';
const SESSION_KEY = 'bankguard_session_v1';
const EMAIL_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;

function readJson(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeJson(key, value) {
  window.localStorage.setItem(key, JSON.stringify(value));
}

function bytesToHex(buffer) {
  return Array.from(new Uint8Array(buffer))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
}

function generateSalt() {
  const bytes = new Uint8Array(16);
  window.crypto.getRandomValues(bytes);
  return bytesToHex(bytes);
}

async function hashPassword(password, salt) {
  const data = new TextEncoder().encode(`${salt}:${password}`);
  const digest = await window.crypto.subtle.digest('SHA-256', data);
  return bytesToHex(digest);
}

export function isValidEmail(email) {
  return EMAIL_RE.test(String(email || '').trim());
}

export function getStoredSession() {
  const session = readJson(SESSION_KEY, null);
  if (!session || typeof session !== 'object' || !session.email) {
    return null;
  }
  return session;
}

export function startGuestSession() {
  const session = {
    name: 'Demo Guest',
    email: 'guest@local-demo',
    role: 'guest',
    signedInAt: new Date().toISOString(),
  };
  writeJson(SESSION_KEY, session);
  return session;
}

export function clearSession() {
  window.localStorage.removeItem(SESSION_KEY);
}

export async function registerUser({ name, email, password }) {
  const cleanName = String(name || '').trim();
  const cleanEmail = String(email || '').trim().toLowerCase();

  if (cleanName.length < 2) {
    throw new Error('Please enter your full name (at least 2 characters).');
  }
  if (!isValidEmail(cleanEmail)) {
    throw new Error('Please enter a valid email address.');
  }
  if (String(password || '').length < 8) {
    throw new Error('Password must be at least 8 characters long.');
  }

  const users = readJson(USERS_KEY, []);
  if (users.some((u) => u.email === cleanEmail)) {
    throw new Error('An account with this email already exists. Please sign in.');
  }

  const salt = generateSalt();
  const passwordHash = await hashPassword(password, salt);

  const newUser = {
    id: Date.now(),
    name: cleanName,
    email: cleanEmail,
    salt,
    passwordHash,
    createdAt: new Date().toISOString(),
  };
  writeJson(USERS_KEY, [...users, newUser]);

  const session = {
    name: newUser.name,
    email: newUser.email,
    role: 'analyst',
    signedInAt: new Date().toISOString(),
  };
  writeJson(SESSION_KEY, session);
  return session;
}

export async function loginUser({ email, password }) {
  const cleanEmail = String(email || '').trim().toLowerCase();
  if (!isValidEmail(cleanEmail)) {
    throw new Error('Please enter a valid email address.');
  }
  if (!password) {
    throw new Error('Please enter your password.');
  }

  const users = readJson(USERS_KEY, []);
  const user = users.find((u) => u.email === cleanEmail);
  if (!user) {
    throw new Error('No account found for this email. Create an account first or continue as guest.');
  }

  const candidateHash = await hashPassword(password, user.salt);
  if (candidateHash !== user.passwordHash) {
    throw new Error('Incorrect password. Please try again.');
  }

  const session = {
    name: user.name,
    email: user.email,
    role: 'analyst',
    signedInAt: new Date().toISOString(),
  };
  writeJson(SESSION_KEY, session);
  return session;
}
