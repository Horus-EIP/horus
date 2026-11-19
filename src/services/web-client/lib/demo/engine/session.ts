/** Demo persona switching (the demo bar's role switch) and reset. */
import type { DemoRole } from "@/lib/demo/types";
import { DEMO_SESSION_TOKEN, currentRole, flushState, getState, mutate, pushAction, resetState } from "@/lib/demo/engine/state";

export const PERSONA_FOR_ROLE: Record<DemoRole, string> = {
  user: "horus.user",
  manager: "horus.manager",
  admin: "horus.admin",
};

function ensureToken(): void {
  try {
    window.localStorage.setItem("auth_token", DEMO_SESSION_TOKEN);
  } catch {
    // ignore: storage blocked
  }
}

/** Sign in as the demo persona for `role` (creates or re-enables it if needed). */
export function switchPersona(role: DemoRole): void {
  const from = currentRole();
  mutate((s) => {
    const wanted = PERSONA_FOR_ROLE[role];
    let user = s.users.find((u) => u.username === wanted);
    if (!user) {
      user = { id: s.next.user++, username: wanted, role, is_active: true };
      s.users.push(user);
    }
    user.role = role;
    user.is_active = true;
    s.username = user.username;
    const now = new Date().toISOString();
    if (!s.loggedIn) {
      pushAction(s, { kind: "session.login", at: now, actor: user.username, role });
    } else if (from && from !== role) {
      pushAction(s, { kind: "session.role_switched", at: now, actor: user.username, from, to: role });
    }
    s.loggedIn = true;
  });
  flushState();
  ensureToken();
}

export function resetDemo(): void {
  resetState();
  ensureToken();
}

export function demoPersona(): { username: string; role: DemoRole | null; loggedIn: boolean } {
  const s = getState();
  return { username: s.username, role: currentRole(s), loggedIn: s.loggedIn };
}
