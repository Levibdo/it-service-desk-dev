export function percentage(value: string | null) {
  return value === null ? "N/D" : value.replace(".", ",") + "%";
}

export function filterQuery(fields: FormData) {
  const params = new URLSearchParams();
  for (const [key, entry] of fields) {
    const value = String(entry).trim();
    if (value) params.set(key, key === "from" || key === "to" ? value + ":00Z" : value);
  }
  return params.toString();
}

export function delay(seconds: number) {
  return seconds === 0 ? "Sem atraso" : "Atraso de " + seconds.toLocaleString("pt-BR") + " s";
}
