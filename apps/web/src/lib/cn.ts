/**
 * Join conditional class names — tiny alternative to clsx for this codebase.
 * Falsy values are skipped; result is trimmed.
 */
export function cn(
  ...parts: Array<string | false | null | undefined>
): string {
  return parts.filter(Boolean).join(" ");
}
