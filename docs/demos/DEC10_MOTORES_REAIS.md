# ConfIA — ensaio com os dois motores reais para 10/12/2026

**Objetivo:** executar o SPECIALIZED (Lean e Semantic B) e o DYNAMIC
(preparação/rubrica por IA, Grader, Reviewer e Reconciliation), com sessão
autenticada, mesma aplicação e resultados não simulados.

**Estado desta entrega:** inicializador e testes offline adicionados; a
disponibilidade real dos modelos, correção matemática e exibição no Mac
dependem da execução com a chave do proprietário. Não afirmar "live aprovado"
até conferir respostas e rastros reais. Não há garantia de acurácia de soluções
inéditas ou de correção oficial. Reconhecimento manuscrito no percurso direto
ainda não está ligado à produção automática do Luis.

## Separação do ensaio offline

- O launcher antigo scripts/run_teacher_direct_demo.py **continua offline**:
  exclui a chave e desliga os dois providers; usa 127.0.0.1:8888.
- scripts/run_teacher_direct_live.py preserva **somente**
  OPENAI_API_KEY da sessão de terminal para chamadas reais,
  habilita CONFIA_SEMANTIC_LLM_ENABLED=1 e
  CONFIA_DYNAMIC_LLM_ENABLED=1, e usa **outra base**, em
  artifacts/teacher-direct-live-dec10, na porta 8890.
- CONFIA_SPECIALIZED_POLICY=semantic-b-minimal.v1 ativa o fallback
  Semantic B no caminho de transcrição aceita. O flag
  CONFIA_TME_SEMANTIC_ENABLED=0 é **outro recurso experimental**
  (extração semântica de claims que não foi promovida), não o Semantic B.
- O serviço de auditoria conserva tme_use_lean=True; a compilação real
  precisa do cache Lean/Mathlib local preparado. Não se cria certificado
  formal para os pareceres semânticos.
- Modelos fixados: gpt-6.1-sol (pareceres, reasoning.effort=medium)
  e gpt-4.1 (preparação e sugestão de rubrica). Sucesso do preflight
  local **não comprova** que a conta/API pode usar esses identificadores.

## Antes de executar

No Mac, em um terminal diferente do servidor offline:

~~~sh
cd ~/Documents/confia-teacher-direct-dec10
git pull --ff-only origin codex/teacher-direct-dec10
node --test tests/js/test_specialized_score_layout.cjs
PYTHONPATH="$PWD/app" ~/Documents/confia-lean-auditor/.venv/bin/python -m pytest -q \
  tests/test_teacher_direct_live_launcher.py tests/test_specialized_inline_item_headers.py
~~~

Configure OPENAI_API_KEY **somente no terminal do Mac**. Não envie a
chave por mensagem, não salve em arquivo do projeto nem no Git. Confirme
que está presente sem imprimi-la.

~~~sh
test -n "$OPENAI_API_KEY" && echo "Chave disponível" || echo "Chave ausente"
~~~

Preflight offline (não consulta OpenAI):

~~~sh
~/Documents/confia-lean-auditor/.venv/bin/python scripts/run_teacher_direct_live.py
~~~

Inicie com calls reais habilitadas:

~~~sh
~/Documents/confia-lean-auditor/.venv/bin/python scripts/run_teacher_direct_live.py --serve
~~~

Acesse http://127.0.0.1:8890/, usuário professor.live e a senha
**gerada localmente** que o script imprime. O modo 8888 pode permanecer
em funcionamento; evite misturar as duas janelas.

## Escopo de chamadas, custos e proteção

- Somente requests OpenAI Responses API com store=false, schema
  conhecido, modelos fixados e max_output_tokens pré-definidos.
- Limite inicial: **40 chamadas** por ledger e **US$ 10 de reserva
  operacional** (não equivale a limite garantido da fatura).
- Para ensaios adicionais dos dois motores, o operador pode autorizar
  explicitamente a ampliação para **100 chamadas / US$ 25 de reserva
  total**, preservando no mesmo ledger todos os gastos e tentativas
  anteriores. Pare o servidor e use a opção abaixo (uma única
  autorização, registrada e persistente). Não amplia um ledger que já
  tenha parado por erro sem diagnóstico:

~~~sh
~/Documents/confia-lean-auditor/.venv/bin/python scripts/run_teacher_direct_live.py   --serve --authorize-extended-run
~~~

- **Fase opcional DYNAMIC, com NOVA autorização explícita:** depois da
  extensão anterior, `--authorize-dynamic-run` permite um limite
  **acumulado de 140 chamadas e US$ 35,00 de reserva operacional total**;
  isto acrescenta no máximo 40 chamadas e US$ 10 de reserva, sem reiniciar
  nem apagar o ledger. A autorização deve ser feita pelo operador em
  nova execução do servidor (`--serve --authorize-dynamic-run`),
  com o servidor anterior parado. Não deve ser aplicada automaticamente.
  Para conferência sem custo, execute
  `scripts/diagnose_dynamic_live.py`. Consulte
  [DYNAMIC_LIVE_FIRST_RUN.md](DYNAMIC_LIVE_FIRST_RUN.md).
- Reserva por chamada: até 100 mil tokens de entrada, 4 mil de saída
  semântica ou 10 mil de saída de preparação; corpo até 64 KiB.
  Bloqueios antecedem o transporte externo.
- max_retries=0 nos providers atuais. Em erro de transporte, status
  remoto ou contrato do envelope, o launcher interrompe novas
  chamadas. **Não delete o ledger** para contornar o limite.
- Ledger artifacts/teacher-direct-live-dec10/budget-control/provider-ledger.jsonl.
  Contém timestamps, hashes, modelo, contagem e uso quando retornado,
  sem prompts, respostas, textos de estudantes ou credenciais.
  O serviço de auditoria mantém sua proveniência própria.
- Para bloquear novas chamadas durante a execução, crie o arquivo
  artifacts/teacher-direct-live-dec10/budget-control/STOP
  e encerre o servidor. Isso não cancela chamadas já aceitas.
- Se o programa for reiniciado, as reservas anteriores continuam
  somadas. Despesas efetivas dependem de cache, modo de processamento
  e tarifas aplicáveis da API. Não repetir chamadas automaticamente.

## Roteiro de confirmação: SPECIALIZED

1. **Solução preparada:** selecionar TME² 2026 P1, escolher
   **Resolução completa** e inserir
   docs/demos/teacher-direct-tme-p1.txt.
2. Conferir análise 20/20, itens, fatos verificados e certificados
   Lean efetivamente registrados, sem atribuir à execução
   formalização de toda a solução.
3. **Solução que exige semântica:** criar outra correção do mesmo P1,
   selecionar item (a) e inserir 35 (ou informar [a] 35 em
   resolução com cabeçalhos explícitos).
4. Conferir se houve chamadas a rubric_decision e examinar
   decisão met / not_met / review, justificativas, citação
   literal e estado do item. **Não presumir 0/3:** testar com
   modelo real. Outras partes ausentes conservam estado
   indeterminado, sem inventar nota global de 20 pontos.

## Roteiro de confirmação: DYNAMIC

1. Professor cria um problema novo: Resolva 2x+6=18, x real.
2. Criar ou sugerir rubrica, conferir e aprovar explicitamente.
   A sugestão por IA pode executar três operações de preparação.
3. Corrigir solução digital 2x+6=18; 2x=12; x=6.
4. Abrir análise: conferir pareceres e proveniência de **Grader**,
   **Reviewer** independente e **Reconciliation**.
5. Repetir em casos com erro e solução parcial com rubrica adequada.
   As notas históricas 10/10, 0/10 e 3/10 são referências de
   ensaios passados, **não resultados garantidos** para as novas
   inferências. Divergência/abstenção exige revisão docente.

A versão deve ser considerada pronta para demonstração **somente**
após a reprodução desses percursos na interface. Essa operação de
demonstração é separada da validação científica com soluções humanas
do TME² e de seus requisitos de consentimento e proteção de dados.
