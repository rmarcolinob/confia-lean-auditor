# Catálogo de features pendentes — ConfIA

Levantamento de 28/10/2026, no commit `8fde840`. Combina três fontes:

- **E2E**: comprovado pela suíte Playwright em [`tests/e2e/`](../tests/e2e/README.md), contra o
  app real (auth ligada, armazenamento em disco, Lean 4.28 + Mathlib). Cada item marcado E2E
  é um `test.fail()` que afirma o comportamento desejado; quando for resolvido, o Playwright
  acusa "expected to fail but passed".
- **Doc**: o próprio repositório declara como pendente, fora de escopo, demo ou limitado.
- **Código**: observado na leitura do código, sem teste dedicado.

Severidade: **Alta** = risco de integridade da avaliação ou bloqueio do fluxo principal;
**Média** = funcionalidade esperada ausente ou enganosa; **Baixa** = acabamento.

## 1. Defeitos

| # | Sev. | Defeito | Evidência | Fonte |
|---|---|---|---|---|
| D1 | Alta | `POST /audit` aceita o papel STUDENT: o aluno obtém a nota sugerida de uma questão de exame aberto antes da decisão e liberação pelo professor. A UI não expõe esse caminho; a API sim. | `main.py:136` · `06-api-contracts` | E2E |
| D2 | Média | Conta ADMIN recarrega a página em loop: o shell não mapeia o papel e chama `location.replace("/")`, e nenhuma rota aceita ADMIN. | `static/shell.js:158-161` · `01-auth` | E2E |
| D3 | Média | Perfis de gestão mostram o selo "! Questões indisponíveis": `app.js` pede `/problems`, que responde 403 para gestores. | `static/app.js:851` · `05-management` | E2E |
| D4 | Baixa | Na "Demonstração textual local", o selo de cada envio quebra em uma letra por linha a 1366 px. | `static/app.js:692` · `04-teacher` | E2E |
| D5 | Baixa | O envio demonstrativo "Ana" contém uma descrição da solução, não uma solução; o motor responde sempre "inconclusivo" e a demo não mostra o motor funcionando. | `static/app.js:45-56` · `04-teacher` | E2E |
| D6 | Média | Sem `CONFIA_ENV`, a auth assume `development` e o registro de reconhecedores assume `production`. | `auth/dependencies.py:23`, `recognition/registry.py:67` | Código |
| D7 | Baixa | A aceitação calcula o hash da revisão sem `exclude_unset` e a verificação usa `exclude_unset=True`; revisões gravadas antes de campos novos no schema falhariam a própria checagem (não reproduzido). | `submissions/store.py:331` vs `:586` | Código |

## 2. Funcionalidades ausentes ou incompletas

### Captura e reconhecimento
| # | Sev. | Pendência | Evidência | Fonte |
|---|---|---|---|---|
| P1 | Alta | Sem Mathpix configurado, o aluno não consegue enviar manuscrito: a prévia sempre usa `mathpix` (503) e "Enviar solução" só habilita com prévia. A mensagem "Tente novamente" sugere falha transitória. Não há envio sem prévia nem provedor alternativo. | `recognition/preview.py:42`, `static/capture/tablet.js:847` · `03-handwriting` | E2E |
| P2 | Média | Provedores `mathpix_image` e `vision_model` reservados, sem implementação; sem MyScript nem PNG como entrada. | `recognition/README.md:9-10`, `docs/P2_HMER_MATHPIX_STROKES.md:34` | Doc |
| P3 | Média | Teste físico em tablet (iPad/Pencil, Android, rejeição de palma, rotação) não executado. | `docs/tablet/03_TESTE_MANUAL_TABLET.md:3`, `docs/CAPTURA_TABLET_P2_CAP_01.md:208-217` | Doc |
| P4 | Média | Timeout do reconhecimento não cancela a chamada remota; reinício pode reexecutar o provedor. Sem rate limit na prévia (chamada paga). | `recognition/README.md:124-143` | Doc |
| P5 | Média | Submissões sem quotas, paginação, retenção, criptografia, backup ou recibo assinado; lock só POSIX local. | `docs/CAPTURA_TABLET_P2_CAP_01.md:342-347` | Doc |

### Transcrição e Análise ConfIA
| # | Sev. | Pendência | Evidência | Fonte |
|---|---|---|---|---|
| P6 | Média | Identidade do revisor é texto livre (padrão `professor-teste-01`), não o professor logado; `reviewer_identity_verified` é `Literal[False]`. | `submissions/schemas.py:176` · `04-teacher` | E2E |
| P7 | Média | A Análise ConfIA roda dentro da requisição HTTP, sem fila, timeout ou cancelamento (20–50 s por questão F2 na suíte). | `docs/P2_CAP_04_AUDIT_BRIDGE.md:93` | Doc + E2E |
| P8 | Média | Solução com resposta final refutada recebe "inconclusivo" (sem nota), não "incorreto": critérios sem evidência ficam indeterminados por desenho. Para o professor, o rótulo é pouco útil. | `rubric/assessment.py` · `07-engine-catalog` | E2E |
| P9 | Baixa | Versão do auditor/bridge não registrada (`auditor_version=null`); reprodutibilidade sem fingerprint de worktree sujo, lockfile ou imagem imutável. | `docs/P2_CAP_04_AUDIT_BRIDGE.md:47`, `docs/GOV_01_AUDIT_REPRODUCIBILITY.md:97-98` | Doc |

### Motor Lean e questões
| # | Sev. | Pendência | Evidência | Fonte |
|---|---|---|---|---|
| P10 | Média | Questões da 1ª fase (Q1, Q3, Q4, Q5, Q8) sem extração e checagem dinâmica de afirmações do aluno nem ajuste de rubrica; só as F2 têm. | `student_claims/registry.py:23-39`, `rubric/adjusters/registry.py:26-32` | Código |
| P11 | Média | Formalizações parciais nas F2: Q1 usa pares lineares; Q3 não deriva sinais dos intervalos; Q5 trata `log10` como dado; Q6 não prova maximização global; Q8 checa fórmulas do aluno por amostras. | `docs/F2_LEAN_STRONG_STATUS.md:19-23` | Doc |
| P12 | Baixa | Incluir uma questão exige editar ~8 pontos de despacho escritos à mão (cadeias de `if` em `extract_claims.py`, `build_attempt.py`, `formal_step_evaluator.py`, mais registries). | — | Código |

### Exames e decisão docente
| # | Sev. | Pendência | Evidência | Fonte |
|---|---|---|---|---|
| P13 | Média | Encerrar exame só pela API (`POST /assessments/{id}/close`); a UI não tem controle. | `static/assessments.js` · `04-teacher` | E2E |
| P14 | Média | "Minhas submissões" do aluno mostra "Enviada" mesmo após o resultado liberado; a nota só aparece dentro do exame. | `03-handwriting` | E2E |
| P15 | Média | Sem reenvio, edição de exame publicado, boletim ou nota oficial; decisão final sem emenda, recurso ou segunda correção; sem histórico de quem editou e liberou. | `docs/P2_ASSMT_01.md:28`, `docs/P2_DEC_01.md:37-40,271-275` | Doc |
| P16 | Baixa | Finalizar e liberar a decisão são irreversíveis e não pedem confirmação. | `static/submissions/decisions.js` | E2E (observado) |
| P17 | Baixa | Submissão sem exame não pode receber decisão. | `docs/P2_DEC_01.md:271` | Doc |

### Institucional, auth e gestão
| # | Sev. | Pendência | Evidência | Fonte |
|---|---|---|---|---|
| P18 | Média | Auth local de MVP: sem cadastro de usuários pela API ou UI (só script), recuperação de senha, OAuth/gov.br, MFA ou rate limit de login. | `docs/CORE_AUTH_01.md:56` | Doc |
| P19 | Média | Rede, escolas, turmas e matrículas só por script de seed; sem tela ou API de escrita. Persistência em JSON (PostgreSQL e integração SEDUC/diário são futuros). | `docs/CORE_INST_01.md:51` | Doc |
| P20 | Baixa | Ano letivo = ano civil UTC: turmas e exames do ano anterior somem das telas em 1º de janeiro. | `institutional/store.py:29-30` | Código |

### TutorIA
| # | Sev. | Pendência | Evidência | Fonte |
|---|---|---|---|---|
| P21 | Média | "Pedir feedback" na prática devolve texto demonstrativo fixo e nunca chama a Análise ConfIA. | `static/tutoria.js:287-290` · `02-student` | E2E |
| P22 | Média | Conteúdos, trilhas, progresso e chat usam dados fixos (`static/demo/`); tentativas ficam só na memória da página. | `docs/TUTORIA_DEMO_01.md:27-33,120-139` · `02-student` | E2E |
| P23 | Baixa | Filtros de tema, dificuldade, série e origem desabilitados: o catálogo não traz esses metadados. | `static/tutoria.js:133-168` · `02-student` | E2E |

### Infra, CI e documentação
| # | Sev. | Pendência | Evidência | Fonte |
|---|---|---|---|---|
| P24 | Média | CI não roda os testes JS (`tests/js/*.cjs`) nem a suíte E2E; o pytest roda duas vezes (`lean_action_ci.yml` e `python_tests.yml`). | `.github/workflows/` | Código |
| P25 | Baixa | Docs desatualizados: `README.md` é o template do GitHub; `MILESTONE_ITA2025F2.md` fala em 20 testes; `recognition/README.md`, `P2_CAP_03A`, `CAPTURA_TABLET_P2_CAP_01` e `P2_ASSMT_01` ainda dizem que não há autenticação ou decisão docente. | ver arquivos citados | Doc |

## 3. O que a suíte comprovou funcionando

- Login por papel (aluno, professor, gestão de escola, gestão de rede), erro genérico, logout
  e rejeição de mutações sem `Origin` de mesma origem.
- Fluxo principal completo pela interface: caderno → prévia → envio com recibo → transcrição
  automática → edição e conferência pelo professor → Análise ConfIA com Lean (10/10 na F2Q1)
  → decisão em rascunho, finalizada e liberada → aluno vê nota e feedback, sem a nota interna
  → indicadores da gestão refletem o fluxo.
- Criação e publicação de exame pelo professor, visível para o aluno; acompanhamento de entregas.
- Escopo de gestão: escola vê só a própria escola; rede vê as duas.
- Fronteiras de papel na API; resposta pública sem caminhos locais nem saída do compilador;
  `problem_id` com path traversal rejeitado.
- Motor: as soluções de referência das 10 questões do catálogo recebem nota máxima com
  certificado Lean verificado; resposta final errada da F2Q1 é refutada formalmente; tentativa
  de injeção não gera código Lean livre.
