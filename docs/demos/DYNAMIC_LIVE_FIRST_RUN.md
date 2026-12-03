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

Se o servidor LIVE ainda estiver em execução: http://127.0.0.1:8890/.
Se não estiver, iniciar com o comando anteriormente utilizado para
scripts/run_teacher_direct_live.py --serve. O modo offline em 8888
não pode ser usado como comprovação de IA real.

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
