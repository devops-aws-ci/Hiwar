/** Small localStorage helpers. */
const LAST_WORKSPACE_KEY = "hiwar_last_workspace";

export function rememberWorkspace(id: number): void {
  localStorage.setItem(LAST_WORKSPACE_KEY, String(id));
}

export function lastWorkspaceId(): number | null {
  const value = Number(localStorage.getItem(LAST_WORKSPACE_KEY));
  return Number.isFinite(value) && value > 0 ? value : null;
}
