# SPECIALIZED — Operabilidade dos cinco problemas TME² 2026

**Escopo:** estabilização do percurso de professor para 10/12. A branch
codex/teacher-direct-dec10 é um produto em avaliação. Este documento
distingue presença de código, testes controlados e execução real no Mac.

## Matriz por camada

| Capacidade | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| Problema e pauta vinculados no catálogo | Código | Código | Código | Código | Código |
| Item individual e resolução completa na entrada docente | Código | Código | Código | Código | Código |
| Cabeçalhos explícitos, sem inferência de item ausente | Código | Código | Código | Código | Código |
| Imagem/PDF original com transcrição conferida por professor | Código | Código | Código | Código | Código |
| Auditor determinístico/PautaEngine e checkers Lean nos passos suportados | Código | Código | Código | Código | Código |
| Semantic B e validação literal de fontes por item | Código | Código | Código | Código | Código |
| Nota, relatório por critérios e revisão docente | Código | Código | Código | Código | Código |
| Adjudicação docente justificada quando falta nota automática | Código | Código | Código | Código | Código |
| Diagrama posicional do aluno representado e confirmado | N/A | P2(a) — código | N/A | N/A | N/A |
| Execução com modelo semântico real confirmada no Mac | Casos P1 confirmados | Pendente | Pendente | Pendente | Pendente |
| Leitura manuscrita automática na entrada direta | Pendente | Pendente | Pendente | Pendente | Pendente |

**Código** significa implementação na branch, não aprovação em produção.
Nenhuma validade científica com soluções humanas é presumida.

### Camada matemática

P1: itens a,b,c,d, pesos 3,5,6,6.
P2: itens a,b,c, pesos 5,7,8, incluindo diagrama do item a.
P3: itens a,b,c, pesos 4,8,8.
P4: itens a,b,c, pesos 4,6,10.
P5: itens a,b,c,d, pesos 6,4,6,4.

O catálogo HTTP publica os itens em statement_blocks[].item_id,
confrontados pelo servidor com pauta.items. O frontend não mantém outra
lista de itens. O backend rejeita itens fora da pauta.

### Camada Lean / formalização

Os cinco motores contam com checkers especializados e podem compilar
provas Lean para proposições locais realmente suportadas. Isso não
significa certificação integral da solução do aluno. Pareceres semânticos
não recebem certificado Lean. Uma falha do compilador não prova que o
aluno errou.

### Camada pedagógica

Ao abrir o item, os critérios ficam visíveis, uma vez por obrigação.
Créditos confirmados e caminhos pendentes são mantidos separados.
Nota numérica com revisão recomendada é legítima quando decidida;
erro técnico não é zero matemático.

### Camada de engenharia — imagem e diagrama

- A entrada direta recebe foto/PDF com transcrição textual digitada e
  confirmada pelo professor. O original é preservado com digest. Não há
  OCR implícito.
- Para P2(a), com imagem JPG/PNG/WebP da solução do aluno, o professor
  pode registrar centro X e posições A–H conforme apareçam no desenho,
  inclusive posições vazias ou incorretas. A conferência visual é
  explícita e independente da conferência do texto.
- Um desenho pode ser a única resposta: a transcrição textual fica
  vazia, enquanto a evidência estruturada fica ligada ao original.
  Nenhuma expressão matemática do gabarito é inventada pelo frontend.
- A topologia A–X–E, B–X–F, C–X–G, D–X–H está fixa no enunciado.
  O módulo confere a transcrição posicional; ele não lê automaticamente
  os números nos pixels. Diagramas em PDFs multipágina exigem revisão
  por percurso apropriado.
- Reconhecimento manuscrito automático, segmentação multipágina e
  reconhecimento de topologia gráfica seguem pendentes da integração
  específica de captura. Não declará-los completos.

### Camada de avaliação — testes sem chamadas pagas

~~~sh
node --test tests/js/test_specialized_all_problems.cjs \
  tests/js/test_specialized_photo_manual.cjs \
  tests/js/test_specialized_p2_diagram_direct.cjs \
  tests/js/test_specialized_item_scope.cjs \
  tests/js/test_specialized_item_decision.cjs \
  tests/js/test_specialized_score_layout.cjs

PYTHONPATH="$PWD/app" ~/Documents/confia-lean-auditor/.venv/bin/python \
  -m pytest -q tests/test_teacher_direct.py \
  tests/test_specialized_inline_item_headers.py \
  tests/test_specialized_semantic_five_problems.py \
  tests/test_semantic_b_quote_scope.py
~~~

Providers controlados nesses testes não demonstram a acurácia do
modelo real. As verificações Lean são locais e específicas de etapas.

### Camada de avaliação — ensaio real no Mac

O modo LIVE usa base isolada da demonstração offline:

~~~sh
~/Documents/confia-lean-auditor/.venv/bin/python \
  scripts/run_teacher_direct_live.py --serve
~~~

Uma ampliação de orçamento deve ser explicitamente autorizada,
sem apagar o ledger de chamadas anteriores.

Exemplo completo P2 para copiar ao clipboard:

~~~sh
~/Documents/confia-lean-auditor/.venv/bin/python \
  scripts/prepare_specialized_five_examples.py \
  --problem 2 --kind full | pbcopy
~~~

Exemplo incorreto P4:

~~~sh
~/Documents/confia-lean-auditor/.venv/bin/python \
  scripts/prepare_specialized_five_examples.py \
  --problem 4 --kind incorrect | pbcopy
~~~

O script mostra no stderr o item que deve ser selecionado no aplicativo.
Todos os exemplos são fixtures sintéticos, não soluções reais do TME².

**Gate de demonstração por problema:** reproduzir no Mac uma solução
correta e uma incorreta ou parcial de cada P1–P5 com modelo real,
verificar pontuação, justificativas por critério, recibos e ação docente.
Em P2, incluir desenho correto e incompleto explicitamente conferidos.
Nunca presumir nota sem executar a auditoria; não publicar pontuação
em nome dos estudantes sem validação e autorização.

### Camada institucional e governança

A apresentação de 10/12 deve separar resultados demonstrativos e
validação científica futura com as soluções humanas do TME².
Proteção de dados, pseudonimização e revisão humana são obrigatórias.

**Critério de conclusão:** os cinco percursos devem funcionar no Mac
com contratos rastreáveis, sem intervenção técnica durante a correção.
Falhas legítimas precisam de diagnóstico e adjudicação docente;
certificação/autonomia institucional requer validação independente.
