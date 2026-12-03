# ConfIA DYNAMIC — primeiro ensaio com dois agentes reais (10/12)

## Objetivo e limites

Validar o fluxo de professor com problema novo, rubrica docente aprovada,
solução digital, Grader real, Reviewer sem acesso às notas do Grader,
Reconciliation por critério e decisão docente. O DYNAMIC não exige
formalização Lean para toda solução; uma decisão semântica nunca é
apresentada como certificado Lean.

**Primeira rodada:** usar rubrica **manual**. Assim evitamos três chamadas
de preparação de rubrica por IA e isolamos o núcleo de avaliação.
Só depois de confirmar o Grader e o Reviewer validar o botão
"Sugerir rubrica com IA".

## Antes da primeira chamada paga

~~~sh
cd ~/Documents/confia-teacher-direct-dec10
git pull --ff-only origin codex/teacher-direct-dec10

PYTHONPATH="$PWD/app" \
~/Documents/confia-lean-auditor/.venv/bin/python \
-m pytest -q tests/test_diagnose_dynamic_live.py

~/Documents/confia-lean-auditor/.venv/bin/python \
scripts/diagnose_dynamic_live.py
~~~

Conferir o campo **pode_ensaio_dynamic_2criterios_sem_preparacao_ia**.
Ele deve estar true. O relatório não consulta OpenAI nem imprime
a chave, o texto do aluno ou os prompts.

O orçamento é o mesmo ledger já usado no SPECIALIZED e acumula todas
as reservas anteriores. Se estiver insuficiente/interrompido, NÃO
apagar ledger, reiniciar contadores, trocar modelos por conta própria
ou fazer chamadas duplicadas. Revisar o diagnóstico antes de ensaiar.
As reservas operacionais não constituem estimativa garantida da fatura.

### Bloqueio real após os testes SPECIALIZED

O primeiro diagnóstico do coordenador mostrou **86 chamadas reservadas**,
todas com resposta, **US$ 24,94 de reserva cumulativa / US$ 25,00** e
14 chamadas restantes no contador. O bloqueio é por reserva (somente
US$ 0,06 disponíveis), não por falha de provider nem por custo real
necessariamente faturado. Essas chamadas e artefatos NÃO devem ser apagados.

Para um novo ensaio, existe uma extensão **opcional, explicitamente
autorizada pelo operador**, para **US$ 35,00 de reserva operacional TOTAL**
e **140 chamadas TOTAL**, acumulando a fase anterior: acréscimo de
**US$ 10 em reserva operacional e 40 chamadas permitidas**.
Não é uma autorização implícita e não equivale a teto de cobrança real.

A opção só funciona se já existir a extensão inicial de
US$ 25 / 100 chamadas, se o ledger estiver íntegro, se o
ensaio não tiver sido interrompido por erro e se não existir
o arquivo STOP. A extensão é permanente/idempotente no ledger; repetir
a flag não concede uma terceira cota.

**Se o operador decidir autorizar esse limite adicional:**

1. Pare o servidor LIVE atual com Control+C.
2. Inicie novamente na pasta do projeto com o comando abaixo, no
   terminal que contém OPENAI_API_KEY (nunca divulgar a chave):

~~~sh
~/Documents/confia-lean-auditor/.venv/bin/python scripts/run_teacher_direct_live.py --serve --authorize-dynamic-run
~~~

3. Em outro terminal, execute o diagnóstico read-only:

~~~sh
~/Documents/confia-lean-auditor/.venv/bin/python scripts/diagnose_dynamic_live.py
~~~

O resultado deve manter chamadas_reservadas=86, trazer
limite_chamadas=140, reserva_maxima_usd=35.00,
reserva_restante_usd=10.06 e
pode_ensaio_dynamic_2criterios_sem_preparacao_ia=true,
**desde que não tenha havido mais chamadas entre as consultas**.
Nunca use --authorize-extended-run como forma de redefinir a fase DYNAMIC.

Se o servidor LIVE já estiver ligado e não houver autorização adicional,
**não tente a avaliação paga** enquanto o diagnóstico permanecer bloqueado.
O modo offline em 8888 não comprova IA real.

## Entrada do professor

**Motor:** DYNAMIC → Novo problema.

- Título: Equação linear — teste do DYNAMIC
- Enunciado: Resolva 2x+6=18 no conjunto dos números reais. Justifique as operações e determine x.
- Pontuação total: 10

Rubrica MANUAL (não clicar em "Sugerir rubrica com IA" neste ensaio):

| Critério | Título | Descrição | Pontos |
|---|---|---|---|
| criterion_1 | Transformação equivalente | Subtrai 6 dos dois membros da equação 2x+6=18, obtendo 2x=12 por uma operação equivalente. | 5 |
| criterion_2 | Conclusão e verificação | Divide por 2 e conclui x=6, verificando que o valor satisfaz a equação original. | 5 |

Adicionar o segundo critério com "Adicionar critério". Conferir a soma
10/10, salvar e **aprovar explicitamente**. Se aparecerem avisos,
lê-los e marcar a confirmação docente. A rubrica e sua versão
devem aparecer como aprovadas antes de continuar.

**Solução digital do aluno:**

~~~text
2x+6=18.
Subtraio 6 de ambos os lados: 2x=12.
Divido por 2: x=6.
Verificação: 2*6+6=18.
~~~

Selecionar "Solução já digital", colar, confirmar e "Corrigir solução".
O app deve preservar a transcrição, executar Grader, criar uma revisão
independente e reconciliar. Não realizar reanálises pagas
repetidas: primeiro inspecionar a auditoria atual.

## Critérios de aprovação do ensaio

- **Preparação:** enunciado fiel e rubrica com dois critérios de 5 pontos,
  aprovada e vinculada à tentativa.
- **Grader:** julgamentos por critério, citações literais do aluno,
  justificativa matemática e recibos de execução real.
- **Reviewer:** novo parecer independente sem notas do Grader no prompt.
  Deve haver recibos por critério, não consenso fictício.
- **Reconciliation:** compara cada critério. Em concordância bem
  fundamentada, espera-se **10/10** (mas não inventar nota).
  Se houver divergência ou abstenção, explicar e solicitar revisão
  humana; não converter automaticamente para zero.
- **Professor:** conferir/usar a sugestão quando determinada;
  se não for, registrar nota humana por critério, com justificativas,
  preservando quem decidiu.
- **Rastreabilidade:** histórico de versões, evidências, proveniência,
  total de chamadas do ledger e separação de decisões automáticas
  e humanas.

## Próximas rodadas

1. Repetir o problema com resposta incorreta para testar zero
   fundamentado, não falha técnica.
2. Criar rubrica com faixas parciais explicitamente autorizadas
   e testar solução incompleta; proibir pontos inventados pelo LLM.
3. Testar o botão "Sugerir rubrica com IA": geração, revisão crítica,
   edição e aprovação antes de corrigir.
4. Testar problemas não lineares, geometria e métodos alternativos,
   distinguindo semântica e verificações exatas.
5. Só então planejar uso em avaliação institucional e captar
   soluções manuscritas automaticamente.

**Estados:** implementation != testes offline != execução real com provider
!= validação científica. Este é um teste sintético controlado; não
usar seus resultados como acurácia medida em alunos reais.
