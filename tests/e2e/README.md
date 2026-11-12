# Suíte funcional E2E (Playwright)

Exercita o ConfIA como um usuário: navegador real contra o FastAPI real, com
autenticação ligada, armazenamento em disco e auditoria Lean de verdade. O único
serviço substituído é o OCR pago (Mathpix), interceptado na rede do navegador.

## Pré-requisitos

```bash
python3 -m venv .venv && .venv/bin/pip install -e .   # na raiz do repositório
lake exe cache get && lake build                       # Mathlib + ConfiaLeanAuditor
cd tests/e2e && npm install                            # @playwright/test
```

O navegador padrão é o Google Chrome do sistema (`channel: "chrome"`). Para
usar o Chromium do Playwright: `npx playwright install chromium` e
`CONFIA_E2E_BROWSER_CHANNEL=chromium`.

## Rodar

```bash
cd tests/e2e
npx playwright test                     # suíte completa (~10 min; o catálogo Lean é a parte lenta)
npx playwright test specs/01-auth.spec.js
npx playwright show-report              # relatório HTML com traces das falhas
```

Cada execução sobe o servidor por `serve.sh` em `127.0.0.1:8765`, com runtime
novo em `$TMPDIR/confia-e2e-runtime` semeado por `seed.py` (rede CETI Centro/Norte,
duas avaliações publicadas, uma conta por papel, senha `confia-e2e`). O
`runtime/` do repositório não é tocado; as execuções do motor gravam em
`artifacts/runs/`, que já é ignorado pelo git.

| Variável | Padrão | Uso |
|---|---|---|
| `CONFIA_E2E_PORT` | `8765` | Porta do servidor de teste |
| `CONFIA_E2E_PYTHON` | `.venv/bin/python` | Interpretador com o pacote instalado |
| `CONFIA_E2E_RUNTIME` | `$TMPDIR/confia-e2e-runtime` | Diretório apagado e semeado a cada execução |
| `CONFIA_E2E_BROWSER_CHANNEL` | `chrome` | Canal do navegador |

## Como ler os resultados

- Teste comum: funcionalidade que existe e funciona.
- `test.fail()` com anotação `bug`, `pendente` ou `limitação`: o teste descreve o
  comportamento desejado e hoje falha de propósito. Quando a lacuna for resolvida,
  o Playwright acusa "expected to fail but passed" — remova o marcador.
- O catálogo consolidado está em [`docs/FEATURES_PENDENTES.md`](../../docs/FEATURES_PENDENTES.md).

| Spec | Cobre |
|---|---|
| `01-auth` | Login por papel, erro genérico, logout, checagem de Origin, ADMIN |
| `02-student` | Início, exames, caderno, banco de questões, prática TutorIA |
| `03-handwriting-to-result` | Fluxo principal em série: manuscrito → recibo → transcrição → Análise ConfIA (Lean) → decisão → liberação → aluno |
| `04-teacher` | Alunos, criação/publicação de exame, acompanhamento, demonstração textual |
| `05-management` | Escopo de escola e de rede |
| `06-api-contracts` | Fronteiras de papel na API, resposta pública da auditoria |
| `07-engine-catalog` | As 10 questões do catálogo com Lean, refutação e injeção |
