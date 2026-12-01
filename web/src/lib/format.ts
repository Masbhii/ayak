const intFmt = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 0 });
const decFmt = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 });
const pctFmt = new Intl.NumberFormat("id-ID", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

export function formatInt(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return intFmt.format(value);
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value !== 0 && Math.abs(value) < 0.01) {
    const abs = Math.abs(value);
    const exp = Math.floor(Math.log10(abs));
    const places = Math.max(0, 3 - exp);
    const text = abs.toFixed(places).replace(/\.?0+$/, "");
    return `${value < 0 ? "-" : ""}${text.replace(".", ",")}`;
  }
  return decFmt.format(value);
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value >= 99.95 && value < 100) return "lebih dari 99,9%";
  if (value > 0 && value < 0.05) return "kurang dari 0,1%";
  return `${pctFmt.format(value)}%`;
}

export function formatIdCell(
  value: string | number | null | undefined,
): string {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

export function formatCell(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") return formatNumber(value);
  return value;
}
