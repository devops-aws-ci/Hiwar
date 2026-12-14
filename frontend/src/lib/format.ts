/** Formatting helpers — UI displays French formats (JJ/MM/AAAA, HH:MM). */

const dateFormatter = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});

const timeFormatter = new Intl.DateTimeFormat("fr-FR", {
  hour: "2-digit",
  minute: "2-digit",
});

const dateTimeFormatter = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

const weekdayFormatter = new Intl.DateTimeFormat("fr-FR", { weekday: "long" });

function parse(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const parsed = new Date(iso);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

/** ISO date/datetime → "JJ/MM/AAAA". */
export function formatDateFR(iso: string | null | undefined): string {
  const d = parse(iso);
  return d ? dateFormatter.format(d) : "—";
}

/** ISO datetime → "HH:MM" (local time). */
export function formatTimeFR(iso: string | null | undefined): string {
  const d = parse(iso);
  return d ? timeFormatter.format(d) : "—";
}

/** ISO datetime → "JJ/MM/AAAA HH:MM". */
export function formatDateTimeFR(iso: string | null | undefined): string {
  const d = parse(iso);
  return d ? dateTimeFormatter.format(d) : "—";
}

/** Local calendar-day key "AAAA-MM-JJ" (groups messages by day). */
export function dayKey(iso: string): string {
  const d = new Date(iso);
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${month}-${day}`;
}

/** Day separator label: "Aujourd'hui", "Hier", or "lundi 03/02/2025". */
export function formatDaySeparator(iso: string): string {
  const d = new Date(iso);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (dayKey(d.toISOString()) === dayKey(today.toISOString())) return "Aujourd'hui";
  if (dayKey(d.toISOString()) === dayKey(yesterday.toISOString())) return "Hier";
  return `${weekdayFormatter.format(d)} ${dateFormatter.format(d)}`;
}

/** File size in bytes → "12,3 Ko" / "1,2 Mo". */
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} o`;
  const units = ["Ko", "Mo", "Go"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} ${units[unit]}`;
}

/** Initials for an avatar ("Alice Martin" → "AM"). */
export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  const first = parts[0]?.[0] ?? "";
  const second = parts.length > 1 ? (parts[parts.length - 1]?.[0] ?? "") : "";
  return (first + second).toUpperCase();
}
