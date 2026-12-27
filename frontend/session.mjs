// Exclusivo da instalação efêmera de tests/integration.sh.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";

if (!/^test_[a-f0-9]{16}$/.test(process.env.DB_NAME) || !process.env.E2E_PASSWORD) {
  throw new Error("Execute a integração isolada.");
}
const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
const page = await browser.newPage();
page.setDefaultTimeout(8000);
page.on("dialog", dialog => dialog.accept());

async function checkLayout(detail = false) {
  for (const width of [1280, 768, 375]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    for (const control of await page.locator("button:visible, input:visible, select:visible, textarea:visible, a:visible").all()) {
      assert.match(await control.ariaSnapshot(), /(?:button|textbox|searchbox|combobox|spinbutton|link) "[^"]+"/);
    }
    if (detail) {
      const pairs = await page.locator("dl dt").evaluateAll(labels => labels.map(label => {
        const value = label.nextElementSibling.getBoundingClientRect();
        const title = label.getBoundingClientRect();
        return Math.abs(title.left - value.left) < 1 && value.top >= title.bottom;
      }));
      assert.equal(pairs.length, 5);
      assert(pairs.every(Boolean));
    }
  }
  await page.setViewportSize({ width: 1280, height: 900 });
}
let step = "proteção de rota";
try {
  await page.goto("http://127.0.0.1:5175/#/usuarios");
  await page.waitForURL("**/#/login");
  assert.equal(await page.locator("html").getAttribute("lang"), "pt-BR");
  await page.getByLabel("Login").waitFor();
  for (const label of ["Login", "Senha"]) {
    await page.keyboard.press("Tab");
    assert(await page.getByLabel(label).evaluate(el => el === document.activeElement));
  }
  await page.keyboard.press("Tab");
  assert(await page.getByRole("button", { name: "Entrar" }).evaluate(el => el === document.activeElement));
  for (const role of ["admin", "technician", "requester"]) {
    step = "login de " + role;
    await page.getByLabel("Login").fill(role + "_demo");
    await page.getByLabel("Senha").fill(process.env.E2E_PASSWORD);
    await page.getByRole("button", { name: "Entrar" }).click();
    await page.getByText("API e banco disponíveis").waitFor();
    assert(await page.evaluate(() => localStorage.length === 0 && sessionStorage.length === 0));
    step = "permissões de " + role;
    if (role === "admin") {
      await page.getByRole("link", { name: "Usuários" }).click();
      await page.getByText(/requester_demo/).first().waitFor();
      await page.getByRole("button", { name: "Nova conta" }).click();
      await page.getByLabel("Nome de exibição").fill("Exemplo Web");
      await page.getByLabel(/Login/).fill("web_demo");
      await page.getByLabel(/Senha/).fill(process.env.E2E_PASSWORD);
      await page.getByRole("button", { name: "Salvar" }).click();
      await page.getByText("Conta criada.").waitFor();
    } else {
      assert.equal(await page.getByRole("link", { name: "Usuários" }).count(), 0);
      await page.goto("http://127.0.0.1:5175/#/usuarios");
      await page.getByRole("alert").waitFor();
    }
    await page.getByRole("button", { name: "Sair" }).click();
    await page.waitForURL("**/#/login");
  }
  async function queue(role) {
    await page.getByLabel("Login").fill(role + "_demo");
    await page.getByLabel("Senha").fill(process.env.E2E_PASSWORD);
    await page.getByRole("button", { name: "Entrar" }).click();
    await page.getByRole("link", { name: "Chamados" }).click();
  }
  async function exit() {
    await page.getByRole("button", { name: "Sair" }).click();
    await page.waitForURL("**/#/login");
  }
  step = "abertura";
  await queue("requester");
  await page.getByRole("button", { name: "Novo chamado" }).waitFor();
  await page.getByRole("button", { name: "Anterior" }).waitFor();
  await checkLayout();
  await page.getByRole("button", { name: "Novo chamado" }).click();
  const form = page.locator("form:visible");
  await form.getByLabel("Título").fill("Teste da fila web");
  await form.getByLabel("Descrição").fill("Falha de conexão fictícia");
  await form.getByLabel("Categoria").selectOption({ label: "Rede" });
  await form.getByLabel("Prioridade").selectOption("P2");
  await form.getByRole("button", { name: "Abrir chamado" }).click();
  await page.getByRole("heading", { name: "Teste da fila web" }).waitFor();
  const number = (await page.locator("h2").innerText()).split("#")[1];
  await exit();

  step = "triagem";
  await queue("admin");
  await page.getByRole("button", { name: "Consultar #" + number, exact: true }).click();
  await page.getByLabel("Motivo").fill("Diagnóstico fictício");
  await page.getByRole("button", { name: "Confirmar triagem" }).click();
  step = "atribuição";
  const technician = page.getByLabel("Técnico responsável");
  await technician.waitFor();
  const value = await technician.locator("option").filter({ hasText: "technician_demo" }).first().getAttribute("value");
  await technician.selectOption(value);
  await page.getByLabel("Motivo").fill("Análise de conectividade");
  await page.getByRole("button", { name: "Atribuir técnico" }).click();
  await page.getByRole("button", { name: "Transferir chamado" }).waitFor();
  await exit();

  step = "consulta do técnico";
  await queue("technician");
  await page.getByRole("button", { name: "Consultar #" + number, exact: true }).click();
  await page.getByRole("heading", { name: "Teste da fila web" }).waitFor();
  step = "atendimento";
  await page.getByLabel("Primeira resposta").fill("Diagnóstico em andamento");
  await page.getByRole("button", { name: "Iniciar atendimento" }).click();
  await page.getByLabel("Solução", { exact: true }).fill("Enlace virtual restaurado");
  await page.getByRole("button", { name: "Registrar solução" }).click();
  await page.getByText("Enlace virtual restaurado").waitFor();
  await exit();
  step = "encerramento";
  await queue("requester");
  await page.getByRole("button", { name: "Consultar #" + number, exact: true }).click();
  await page.getByLabel("Confirmação").fill("Conexão conferida");
  await page.getByRole("button", { name: "Encerrar chamado" }).click();
  await page.getByText("Resolvido → Encerrado").waitFor();
  await checkLayout(true);
  await page.locator("ol li").nth(5).getByText("Conexão conferida").waitFor();
  await exit();
  step = "indicadores e filtros";
  await queue("admin");
  await page.getByRole("link", { name: "Painel" }).click();
  await page.locator(".stats").waitFor();
  await checkLayout();
  step = "pesquisa do painel";
  await page.getByRole("searchbox").fill("fila web");
  await page.locator("select[name=status]").selectOption("closed");
  await page.locator("summary").click();
  await page.locator("select[name=response_sla]").selectOption("met");
  await page.getByRole("button", { name: "Filtrar" }).click();
  step = "total do recorte";
  await page.locator(".stats section:first-child").getByText("1", { exact: true }).waitFor();
  assert.deepEqual(await page.locator(".performance strong").allTextContents(), ["100,00%", "100,00%"]);
  step = "recorte vazio";
  await page.locator("select[name=status]").selectOption("open");
  await page.getByRole("button", { name: "Filtrar" }).click();
  await page.getByText("Nenhum chamado corresponde aos filtros.").waitFor();
  assert.deepEqual(await page.locator(".performance strong").allTextContents(), ["N/D", "N/D"]);
  await exit();
  console.log("Painel, filtros, vazio e alinhamento desktop e mobile verificados.");
  console.log("Ciclo e histórico verificados no navegador.");
  console.log("Três perfis, rotas, cadastro e saída verificados no navegador.");
} catch {
  console.error("Falha no teste do navegador durante " + step);
  process.exitCode = 1;
} finally {
  await browser.close();
}
