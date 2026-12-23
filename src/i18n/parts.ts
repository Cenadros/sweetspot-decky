/** A text of the backend's through its map: whole, or part by part when it's several values in one row ("Alto / Medio"). */
export const translated = (map: Record<string, string>, s: string): string =>
  map[s] || (s.includes(" / ") ? s.split(" / ").map((x) => map[x] || x).join(" / ") : s);
