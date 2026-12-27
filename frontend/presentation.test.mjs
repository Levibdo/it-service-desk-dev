import { test } from "node:test";
import assert from "node:assert/strict";
import { delay, filterQuery, percentage } from "./src/presentation.ts";

test("Distingue ausência de base, zero e percentuais com duas casas", () => {
  assert.deepEqual([null, "0.00", "66.67", "100.00"].map(percentage),
    ["N/D", "0,00%", "66,67%", "100,00%"]);
});

test("Filtra em UTC e preserva símbolos da pesquisa", () => {
  const form = new FormData();
  form.set("q", "  Rede & 50% ");
  form.set("priority", "");
  form.set("from", "2026-03-02T09:00");
  form.set("to", "2026-03-02T11:45");
  form.set("response_sla", "late");
  assert.deepEqual(Object.fromEntries(new URLSearchParams(filterQuery(form))), {
    q: "Rede & 50%", from: "2026-03-02T09:00:00Z", to: "2026-03-02T11:45:00Z", response_sla: "late"
  });
});

test("Exibe segundos de atraso sem arredondar", () => {
  assert.equal(delay(0), "Sem atraso");
  assert.equal(delay(13428), "Atraso de 13.428 s");
});
