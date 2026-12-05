/** Age of an alarm: minutes under 60, hours under 48, then days. Never negative. */
export function ageText(startIso: string, now: number): string {
  const minutes = Math.max(0, Math.floor((now - Date.parse(startIso)) / 60_000));
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours} h`;
  return `${Math.floor(hours / 24)} d`;
}

/** hh:mm:ss in local 24-hour time. */
export function clockText(epochMs: number): string {
  return new Date(epochMs).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}
