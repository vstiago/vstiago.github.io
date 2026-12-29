// @ts-check
import {
  bindHubSearchShortcuts,
  createCommandPalette,
  normalizeSearchText,
  renderEcoMicroBar,
} from "./vendor/ecobr/eco-shell.js";
import { initEcoPrefs } from "./vendor/ecobr/prefs.js";

/**
 * @typedef {"direitos" | "mei" | "estudante" | "saude" | "campo" | "atlas"} PortalId
 */

/**
 * @typedef {object} UnifiedTopic
 * @property {PortalId} portal
 * @property {string} title
 * @property {string} url
 * @property {string} kw
 */

/**
 * @typedef {object} EcosystemSiteEntry
 * @property {string} [id]
 * @property {string} [name]
 * @property {string} [navLabel]
 * @property {string} [url]
 */

/**
 * @typedef {object} EcosystemRegistryPayload
 * @property {EcosystemSiteEntry[]} [sites]
 * @property {string} [devHubUrl]
 */

/** @type {Record<string, string>} */
const PORTAL_LABELS = {
  direitos: "Direitos",
  mei: "MEI & ME",
  estudante: "Estudante",
  saude: "Saúde",
  campo: "Campo",
  atlas: "Atlas Risco",
};

/** @type {UnifiedTopic[]} */
const UNIFIED_TOPICS = [
  // direitos-br (46)
  { portal: "direitos", title: "Bolsa Família e CadÚnico", url: "https://vstiago.github.io/direitos-br/bolsa-familia/", kw: "beneficio social cras nis renda familia auxilio calendario bolsa familia 2027 pagamento 13 decimo terceiro emprestimo" },
  { portal: "direitos", title: "Assinar Carteira × Bolsa Família", url: "https://vstiago.github.io/direitos-br/emprego/", kw: "emprego clt regra protecao bolsa familia salario" },
  { portal: "direitos", title: "Minha Casa, Minha Vida", url: "https://vstiago.github.io/direitos-br/mcmv/", kw: "habitacao financiamento casa propria moradia faixa fgts" },
  { portal: "direitos", title: "Reforma Casa Brasil", url: "https://vstiago.github.io/direitos-br/reforma-casa-brasil/", kw: "reforma moradia credito habitacional" },
  { portal: "direitos", title: "Inquilinato e Aluguel", url: "https://vstiago.github.io/direitos-br/inquilinato/", kw: "aluguel contrato caucao fiador despejo reajuste" },
  { portal: "direitos", title: "Distrato de Imóvel na Planta", url: "https://vstiago.github.io/direitos-br/distrato-imovel/", kw: "construtora atraso entrega devolucao imovel" },
  { portal: "direitos", title: "Salário Líquido CLT (INSS e IRRF)", url: "https://vstiago.github.io/direitos-br/salario-liquido/", kw: "desconto folha pagamento clt salario minimo irrf 1743 2027" },
  { portal: "direitos", title: "Rescisão Trabalhista, Férias e 13º", url: "https://vstiago.github.io/direitos-br/rescisao/", kw: "demissao justa causa aviso previo multa fgts ferias decimo terceiro salario 13" },
  { portal: "direitos", title: "Seguro-Desemprego CLT", url: "https://vstiago.github.io/direitos-br/seguro-desemprego/", kw: "demissao parcelas seguro desemprego emprego" },
  { portal: "direitos", title: "Abono Salarial PIS/PASEP", url: "https://vstiago.github.io/direitos-br/abono/", kw: "pis pasep abono salarial calendario 2027 2874 salario minimo 1743" },
  { portal: "direitos", title: "FGTS Saque-Aniversário vs. Rescisão", url: "https://vstiago.github.io/direitos-br/fgts-saque-aniversario/", kw: "fgts saldo bloqueio aniversario rescisao" },
  { portal: "direitos", title: "Empregado Doméstico (eSocial / DAE)", url: "https://vstiago.github.io/direitos-br/empregado-domestico/", kw: "diarista empregada domestica dae ferias esocial" },
  { portal: "direitos", title: "Adicionais CLT (Hora Extra e Noturno)", url: "https://vstiago.github.io/direitos-br/adicionais-clt/", kw: "hora extra adicional noturno insalubridade periculosidade" },
  { portal: "direitos", title: "Aposentadoria INSS (Tempo e Idade)", url: "https://vstiago.github.io/direitos-br/inss/", kw: "previdencia aposentadoria contribuicao regra transicao calendario inss 2027 pagamento 1743" },
  { portal: "direitos", title: "Auxílio-Doença e BPC/LOAS", url: "https://vstiago.github.io/direitos-br/incapacidade/", kw: "bpc loas idoso pcd incapacidade auxilio doenca pericia inss" },
  { portal: "direitos", title: "MEI 2027 & Comparador CLT × PJ", url: "https://vstiago.github.io/direitos-br/mei/", kw: "mei clt pj simples nacional tributos salario" },
  { portal: "direitos", title: "Programa Acredita e ProCred 360", url: "https://vstiago.github.io/direitos-br/acredita/", kw: "credito cadunico pequeno negocio empreendedor juros" },
  { portal: "direitos", title: "Move Brasil (Apps, Táxis e Entregadores)", url: "https://vstiago.github.io/direitos-br/move-brasil/", kw: "motorista aplicativo uber ifood taxi caminhao frota credito" },
  { portal: "direitos", title: "PRONAF Rural (Custeio e Investimento)", url: "https://vstiago.github.io/direitos-br/pronaf/", kw: "agricultura familiar campo credito rural safra caf" },
  { portal: "direitos", title: "PAA — Venda de Alimentos ao Governo", url: "https://vstiago.github.io/direitos-br/paa/", kw: "programa aquisicao alimentos caf agricultura familiar" },
  { portal: "direitos", title: "ProUni (100%/50%) e FIES", url: "https://vstiago.github.io/direitos-br/prouni-fies/", kw: "bolsa faculdade ensino superior financiamento enem prouni fies" },
  { portal: "direitos", title: "Pé-de-Meia Licenciaturas (CAPES)", url: "https://vstiago.github.io/direitos-br/pe-de-meia-licenciaturas/", kw: "licenciatura professor bolsa capes enem sisu" },
  { portal: "direitos", title: "Passe Livre Interestadual PcD", url: "https://vstiago.github.io/direitos-br/passe-livre-pcd/", kw: "gratuidade onibus interestadual deficiencia pcd viagem" },
  { portal: "direitos", title: "Isenção de Veículo PcD (IPI e IOF)", url: "https://vstiago.github.io/direitos-br/isencao-veiculo-pcd/", kw: "carro pcd isencao ipi iof veiculo adaptacao" },
  { portal: "direitos", title: "CNH Social (Carteira Gratuita)", url: "https://vstiago.github.io/direitos-br/cnh-social/", kw: "habilitacao gratuita carteira motorista cadunico detran" },
  { portal: "direitos", title: "Seguro-Defeso (Pescador Artesanal)", url: "https://vstiago.github.io/direitos-br/seguro-defeso/", kw: "pesca defeso rgp piracema beneficio" },
  { portal: "direitos", title: "Trânsito (CTB): Pontos CNH e Multas", url: "https://vstiago.github.io/direitos-br/transito-ctb/", kw: "cnh pontuacao 20 30 40 sne desconto 40 multa infracao" },
  { portal: "direitos", title: "Atendimento Prioritário, Meia-Entrada & ID Jovem", url: "https://vstiago.github.io/direitos-br/prioridades-meia-entrada/", kw: "fila prioridade id jovem cinema transporte onibus" },
  { portal: "direitos", title: "Direitos do Consumidor (CDC)", url: "https://vstiago.github.io/direitos-br/cdc/", kw: "produto defeito garantia arrependimento compra online cobranca indevida" },
  { portal: "direitos", title: "Voo Atrasado ou Bagagem (ANAC)", url: "https://vstiago.github.io/direitos-br/anac/", kw: "passagem aerea atraso cancelamento overbooking bagagem voo" },
  { portal: "direitos", title: "Conta de Luz e Tarifa Social (ANEEL)", url: "https://vstiago.github.io/direitos-br/aneel/", kw: "luz do povo energia tarifa social desconto queda energia" },
  { portal: "direitos", title: "Celular, Internet e TV (ANATEL)", url: "https://vstiago.github.io/direitos-br/anatel/", kw: "telefonia operadora fidelidade multa cobranca cancelamento internet" },
  { portal: "direitos", title: "Planos de Saúde (Reajustes e Carências ANS)", url: "https://vstiago.github.io/direitos-br/ans/", kw: "plano saude carencia reajuste negativa cobertura ans" },
  { portal: "direitos", title: "Ônibus Interestadual e Rodoviário (ANTT)", url: "https://vstiago.github.io/direitos-br/onibus-antt/", kw: "onibus viagem rodoviaria atraso bagagem idoso passageiro" },
  { portal: "direitos", title: "Farmácia Popular (Remédios Gratuitos)", url: "https://vstiago.github.io/direitos-br/farmacia-popular/", kw: "medicamento gratuito saude sus receita fralda dignidade menstrual" },
  { portal: "direitos", title: "Onde Retirar Remédio no SUS", url: "https://vstiago.github.io/direitos-br/rename/", kw: "remedio sus ubs posto saude alto custo farmacia lista medicamentos rename" },
  { portal: "direitos", title: "Falta de Medicamento no SUS (Ouvidoria 136)", url: "https://vstiago.github.io/direitos-br/falta-sus/", kw: "remedio em falta sus defensoria ouvidoria 136 tema 6" },
  { portal: "direitos", title: "Golpe no Pix (Bloqueio MED)", url: "https://vstiago.github.io/direitos-br/pix-med/", kw: "fraude golpe banco devolucao pix med boletim" },
  { portal: "direitos", title: "Cartão Rotativo e Empréstimo Consignado", url: "https://vstiago.github.io/direitos-br/rotativo-consignado/", kw: "juros cartao credito teto 100 consignado inss banco" },
  { portal: "direitos", title: "Renegociação de Dívidas (Superendividamento)", url: "https://vstiago.github.io/direitos-br/superendividamento/", kw: "divida banco minimo existencial renegociacao conciliacao" },
  { portal: "direitos", title: "Limpar Nome e Negativação Indevida", url: "https://vstiago.github.io/direitos-br/negativacao/", kw: "serasa spc nome sujo caducidade protesto" },
  { portal: "direitos", title: "Isenção de IR por Doença Grave", url: "https://vstiago.github.io/direitos-br/ir-doenca-grave/", kw: "aposentadoria pensao doenca grave isencao ir imposto renda" },
  { portal: "direitos", title: "Imposto de Renda Anual (IRPF)", url: "https://vstiago.github.io/direitos-br/irpf-anual/", kw: "isencao receita federal irpf 5 mil declaracao" },
  { portal: "direitos", title: "Cashback da Reforma Tributária (CBS/IBS)", url: "https://vstiago.github.io/direitos-br/cashback-reforma/", kw: "devolucao imposto gas luz agua cesta basica cadunico" },
  { portal: "direitos", title: "Gratuidade de Justiça e Defensoria", url: "https://vstiago.github.io/direitos-br/gratuidade-justica/", kw: "defensoria publica advogado gratuito juizado processo" },
  { portal: "direitos", title: "Pensão Alimentícia", url: "https://vstiago.github.io/direitos-br/pensao-alimenticia/", kw: "alimentos filho revisao atraso execucao" },
  // mei-br (28)
  { portal: "mei", title: "Ocupações Permitidas (CNAE MEI)", url: "https://vstiago.github.io/mei-br/cnae-mei/", kw: "471 ocupacoes atividade cnae permitido anexo xi mei" },
  { portal: "mei", title: "Desenquadramento e Transição MEI → ME", url: "https://vstiago.github.io/mei-br/desenquadramento/", kw: "estourou limite faturamento microempresa simples nacional 80" },
  { portal: "mei", title: "Perdão e Regularização de Dívidas MEI", url: "https://vstiago.github.io/mei-br/perdao-dividas/", kw: "prescricao divida ativa pgfn lc 238 mei" },
  { portal: "mei", title: "Contratar 1 ou 2 Funcionários no MEI", url: "https://vstiago.github.io/mei-br/funcionario-mei/", kw: "custo empregado salario minimo inss fgts mei" },
  { portal: "mei", title: "Preço de Venda e Nota Fiscal (NFS-e)", url: "https://vstiago.github.io/mei-br/preco-nota-fiscal/", kw: "precificacao margem lucro nfse nfe maed nota fiscal mei cancelar nota fiscal erro emitir 2027 nt 009" },
  { portal: "mei", title: "Vender para o Governo (Licitações PNCP)", url: "https://vstiago.github.io/mei-br/vender-governo/", kw: "editais compras publicas pncp dispensa contrata brasil mei" },
  { portal: "mei", title: "Imposto de Renda do MEI (IRPF)", url: "https://vstiago.github.io/mei-br/mei-irpf/", kw: "lucro isento presuncao irpf pessoa fisica mei" },
  { portal: "mei", title: "Fator R e Pró-Labore na Microempresa", url: "https://vstiago.github.io/mei-br/fator-r/", kw: "anexo iii anexo v simples nacional pro labore 28 fator r" },
  { portal: "mei", title: "Previdência e Aposentadoria do MEI", url: "https://vstiago.github.io/mei-br/previdencia-mei/", kw: "inss mei complementacao gps 1910 salario maternidade" },
  { portal: "mei", title: "Reforma Tributária na ME (IBS/CBS)", url: "https://vstiago.github.io/mei-br/reforma-tributaria-me/", kw: "ibs cbs reforma tributaria das hibrido microempresa adiada stf cbs 10 4 tabela simples 2027" },
  { portal: "mei", title: "Exportação de Serviços MEI e ME (IOF 0%)", url: "https://vstiago.github.io/mei-br/exportacao-servicos/", kw: "dolar euro exterior invoice cambio iof iss pis cofins" },
  { portal: "mei", title: "Importação de Produtos (RTS/DUIMP & NCM)", url: "https://vstiago.github.io/mei-br/importacao-produtos/", kw: "importacao produtos ncm ii ipi pis cofins icms rts importa facil duimp siscomex radar afrmm china eua" },
  { portal: "mei", title: "Exportação de Produtos (Exporta Fácil / DU-E)", url: "https://vstiago.github.io/mei-br/exportacao-produtos/", kw: "exportacao produtos exporta facil due siscomex radar ncm imunidade icms ipi pis cofins ibs cbs reintegra drawback cambio iof zero simples teto" },
  { portal: "mei", title: "Conflitos MEI: CLT, Seguro-Desemprego e Bolsa", url: "https://vstiago.github.io/mei-br/conflitos-mei/", kw: "acumular mei clt seguro desemprego bolsa familia socio" },
  { portal: "mei", title: "Crédito para MEI e ME (ProCred 360 e Pronampe)", url: "https://vstiago.github.io/mei-br/credito-mei/", kw: "emprestimo juro baixo procred pronampe acredita credito" },
  { portal: "mei", title: "Livro-Caixa MEI e Importação de Extrato", url: "https://vstiago.github.io/mei-br/livro-caixa/", kw: "extrato ofx csv xlsx receitas despesas relatorio mensal" },
  { portal: "mei", title: "Guia .gov.br Anti-Golpe e Obrigações MEI", url: "https://vstiago.github.io/mei-br/guia-mei/", kw: "boleto falso taxa fraudulenta abertura mei dasn gov br" },
  { portal: "mei", title: "Segregação PGDAS-D (Monofásicos e ST)", url: "https://vstiago.github.io/mei-br/segregacao-pgdas/", kw: "pgdas monofasico icms st iss retido recuperacao 60 meses" },
  { portal: "mei", title: "Simples Nacional vs. Lucro Presumido", url: "https://vstiago.github.io/mei-br/simples-vs-presumido/", kw: "regime tributario anexo iv microempresa imposto tabela simples nacional 2027 regime de caixa cgsn 196" },
  { portal: "mei", title: "Nanoempreendedor × MEI × ME", url: "https://vstiago.github.io/mei-br/nanoempreendedor-mei-me/", kw: "nanoempreendedor lc 214 teto comparar mei me" },
  { portal: "mei", title: "Retirada de Sócios ME e Trava 50k", url: "https://vstiago.github.io/mei-br/retirada-socios-me/", kw: "pro labore distribuicao lucros dre 50 mil slu ltda" },
  { portal: "mei", title: "Parcelamento de Dívidas MEI e Simples", url: "https://vstiago.github.io/mei-br/parcelamento-dividas/", kw: "das atrasado divida ativa pgfn 60x simples nacional" },
  { portal: "mei", title: "Margem por Canal de Venda e DIFAL", url: "https://vstiago.github.io/mei-br/unit-economics-difal/", kw: "marketplace taxa cartao ifood frete difal icms margem" },
  { portal: "mei", title: "Rescisão de Equipe (MEI e ME)", url: "https://vstiago.github.io/mei-br/rescisao-equipe-mei-me/", kw: "demissao funcionario trct ferias 13 custo patronal" },
  { portal: "mei", title: "Calendário de Obrigações MEI e ME", url: "https://vstiago.github.io/mei-br/calendario-obrigacoes/", kw: "prazos vencimento das dasn pgdas det ics" },
  { portal: "mei", title: "Capital de Giro e Impacto do Split Payment", url: "https://vstiago.github.io/mei-br/capital-de-giro-split/", kw: "caixa split payment fluxo pagamento reforma tributaria" },
  { portal: "mei", title: "Conferência de Nota Fiscal", url: "https://vstiago.github.io/mei-br/validador-xml/", kw: "xml nfe nfse validar nota fiscal ibs cbs" },
  { portal: "mei", title: "Raio-X do MEI e ME (Diagnóstico 60s)", url: "https://vstiago.github.io/mei-br/raio-x/", kw: "faturamento limite mei 81 mil abrir fechar cnpj diagnostico" },
  // estudante-br (28)
  { portal: "estudante", title: "Simulador SISU (Notas e Chances)", url: "https://vstiago.github.io/estudante-br/sisu/", kw: "enem nota de corte universidade emec pesos acessounico datas sisu 2027 edital 98" },
  { portal: "estudante", title: "ENEM fora do SISU (USP, Unicamp, Unesp)", url: "https://vstiago.github.io/estudante-br/enem-proprio/", kw: "enem usp fuvest unicamp comvest unesp vunesp vestibular proprio fora do sisu 2027" },
  { portal: "estudante", title: "Lei de Cotas Universitárias", url: "https://vstiago.github.io/estudante-br/cotas/", kw: "escola publica renda ppi quilombola pcd enquadramento" },
  { portal: "estudante", title: "FIES e FIES Social", url: "https://vstiago.github.io/estudante-br/fies/", kw: "financiamento estudantil faculdade parcela renda 2 via boleto fies caixa sifesweb desenrola" },
  { portal: "estudante", title: "ProUni (Bolsas 100% e 50%)", url: "https://vstiago.github.io/estudante-br/prouni/", kw: "prouni bolsa integral parcial renda per capita faculdade privada documentacao prouni 2027 inscricoes" },
  { portal: "estudante", title: "Vestibulares Seriados (PAS, PISM, SSA, Provão)", url: "https://vstiago.github.io/estudante-br/seriados/", kw: "pas unb pism ufjf ssa upe provao paulista psc ufam seriado" },
  { portal: "estudante", title: "Vagas Olímpicas e Olimpíadas Científicas", url: "https://vstiago.github.io/estudante-br/olimpiadas/", kw: "obmep obf obi onhb oba medalha vaga olimpica calendario" },
  { portal: "estudante", title: "Bolsas e Auxílios (Pé-de-Meia e PNAES)", url: "https://vstiago.github.io/estudante-br/bolsas/", kw: "pe de meia pnaes pibic permanencia estudante" },
  { portal: "estudante", title: "CR, IRA, CRA e Risco de Jubilamento", url: "https://vstiago.github.io/estudante-br/cr-ira/", kw: "coeficiente rendimento ira cra media ponderada jubilamento conversao" },
  { portal: "estudante", title: "Extensão Universitária (10%) e Horas ACC", url: "https://vstiago.github.io/estudante-br/extensao-acc/", kw: "curricularizacao extensao horas complementares acc graduacao" },
  { portal: "estudante", title: "Direitos em Faculdade Privada (IES)", url: "https://vstiago.github.io/estudante-br/ies-privada/", kw: "mensalidade reajuste retencao documentos diploma digital transferencia ex officio" },
  { portal: "estudante", title: "Gerador e Validador ABNT Offline", url: "https://vstiago.github.io/estudante-br/abnt/", kw: "abnt nbr 6023 10520 14724 referencia bibliografica citacao tcc" },
  { portal: "estudante", title: "Pós-Graduação, CAPES/CNPq e Sucupira", url: "https://vstiago.github.io/estudante-br/pos-graduacao/", kw: "mestrado doutorado bolsa capes cnpq sucupira ppg prorrogação 180 dias" },
  { portal: "estudante", title: "Redação ENEM (Critérios do INEP)", url: "https://vstiago.github.io/estudante-br/redacao/", kw: "competencias redacao enem rascunho correcao" },
  { portal: "estudante", title: "Simulados ENEM e Revisão Inteligente", url: "https://vstiago.github.io/estudante-br/estudo/", kw: "flashcards questoes simulado estudo revisao" },
  { portal: "estudante", title: "Estimador TRI e Cronograma de Estudos (.ics)", url: "https://vstiago.github.io/estudante-br/tri-cronograma/", kw: "tri acertos enem nota estimada cronograma calendario ics" },
  { portal: "estudante", title: "Ensino Técnico (IFs, ETEC e Partiu IF)", url: "https://vstiago.github.io/estudante-br/tecnico/", kw: "instituto federal etec vestibulinho curso tecnico" },
  { portal: "estudante", title: "Busca de Cursos Técnicos (17 mil cursos)", url: "https://vstiago.github.io/estudante-br/catalogo-tecnico/", kw: "cnct catalogo curso tecnico carga horaria" },
  { portal: "estudante", title: "EJA e ENCCEJA (Terminar os Estudos)", url: "https://vstiago.github.io/estudante-br/eja/", kw: "supletivo encceja certificacao ensino medio" },
  { portal: "estudante", title: "Frequência Escolar (75% e 80%)", url: "https://vstiago.github.io/estudante-br/frequencia/", kw: "faltas reprovacao pe de meia frequencia minima 1000 reais pe de meia conclusao calendario 2027" },
  { portal: "estudante", title: "Inclusão Escolar (AEE) e Educação Básica", url: "https://vstiago.github.io/estudante-br/basica/", kw: "atendimento educacional especializado aee matricula" },
  { portal: "estudante", title: "Creche, Transporte (PNATE) e Merenda (PNAE)", url: "https://vstiago.github.io/estudante-br/creche-transporte/", kw: "creche vaga infantil tema 548 pnate transporte escolar pnae merenda" },
  { portal: "estudante", title: "Acessibilidade e Atendimento Especializado em Provas", url: "https://vstiago.github.io/estudante-br/acessibilidade-provas/", kw: "atendimento especializado tempo adicional lactante sabatista enem prova" },
  { portal: "estudante", title: "Busca de Escolas e Nota IDEB (181 mil escolas)", url: "https://vstiago.github.io/estudante-br/escolas/", kw: "censo escolar inep ideb escola por cidade" },
  { portal: "estudante", title: "Auditor de Lista de Material Escolar", url: "https://vstiago.github.io/estudante-br/material-escolar/", kw: "itens proibidos papelaria uso coletivo lei" },
  { portal: "estudante", title: "Direitos do Estágio (Férias e Provas)", url: "https://vstiago.github.io/estudante-br/estagio/", kw: "recesso bolsa auxilio carga horaria dia de prova" },
  { portal: "estudante", title: "Jovem Aprendiz (Salário e Regras)", url: "https://vstiago.github.io/estudante-br/aprendiz/", kw: "contrato aprendizagem idade carga horaria fgts" },
  { portal: "estudante", title: "Meia-Entrada e Passe Livre Estudantil", url: "https://vstiago.github.io/estudante-br/meia-entrada/", kw: "cie carteira estudante transporte cinema show" },
  // saude-br (32)
  { portal: "saude", title: "Medicamentos: ANVISA, CMED e Preço Máximo", url: "https://vstiago.github.io/saude-br/medicamentos/", kw: "remedio generico cmed pmc pmvg icms anvisa preco maximo farmacia" },
  { portal: "saude", title: "Farmácia Popular (41 itens gratuitos)", url: "https://vstiago.github.io/saude-br/farmacia-popular/", kw: "farmacia popular gratuidade receita fralda dignidade menstrual procuracao" },
  { portal: "saude", title: "Planejador de Cesta de Medicamentos", url: "https://vstiago.github.io/saude-br/cesta-medicamentos/", kw: "cesta medicamentos sus pfpb generico preco comparar uf" },
  { portal: "saude", title: "RENAME e Falta de Medicamento no SUS", url: "https://vstiago.github.io/saude-br/falta-sus/", kw: "rename cbaf ceaf lme alto custo falta remedio ouvsus 136 defensoria" },
  { portal: "saude", title: "Calendário LME / CEAF (.ics)", url: "https://vstiago.github.io/saude-br/calendario-lme/", kw: "calendario lme ceaf renovacao pcdt ics lembrete alto custo" },
  { portal: "saude", title: "Validador de Receitas e Controlados", url: "https://vstiago.github.io/saude-br/validador-receitas/", kw: "receita controlada validade anvisa 344 rdc 471 icp brasil glp1 talidomida anabolizante" },
  { portal: "saude", title: "Índice CONITEC e PCDTs", url: "https://vstiago.github.io/saude-br/conitec-pcdts/", kw: "conitec pcdt ddt diretriz incorporacao portaria sus medicamento" },
  { portal: "saude", title: "Importação Excepcional PF (ANVISA)", url: "https://vstiago.github.io/saude-br/importacao-pf/", kw: "importacao remedio anvisa rdc 81 rdc 660 cannabis bagagem alfandega receita federal" },
  { portal: "saude", title: "Unidades SUS Próximas (CNES)", url: "https://vstiago.github.io/saude-br/unidades-sus/", kw: "ubs upa caps ceo posto saude sus cnes odontologia cacon unacon cer hemocentro" },
  { portal: "saude", title: "Calendário Nacional de Vacinação (PNI 2026)", url: "https://vstiago.github.io/saude-br/vacinas/", kw: "vacina pni sus calendario infantil gestante idoso adulto ics" },
  { portal: "saude", title: "Direitos da Gestante e Triagem Neonatal", url: "https://vstiago.github.io/saude-br/gestante-neonatal/", kw: "gestante maternidade rede alyne acompanhante parto teste pezinho neonatal sus" },
  { portal: "saude", title: "Saúde Mental e Rede RAPS / CAPS", url: "https://vstiago.github.io/saude-br/saude-mental-raps/", kw: "saude mental caps raps lei 10216 cvv 188 internacao involuntaria porta aberta" },
  { portal: "saude", title: "TFD — Tratamento Fora de Domicílio no SUS", url: "https://vstiago.github.io/saude-br/tfd-sus/", kw: "tfd tratamento fora domicilio transporte ajuda custo 50km acompanhante sus" },
  { portal: "saude", title: "OPM no SUS (Tabela SIGTAP Grupo 07)", url: "https://vstiago.github.io/saude-br/opm-sigtap/", kw: "opm ortese protese sigtap datasus cer oficina ortopedica cadeira rodas" },
  { portal: "saude", title: "Doação de Sangue e Medula Óssea (REDOME)", url: "https://vstiago.github.io/saude-br/doacao-sangue-medula/", kw: "doacao sangue medula ossea redome folga clt isencao concurso lei 13656" },
  { portal: "saude", title: "Planos de Saúde (ANS): Reajuste e Faixa Etária", url: "https://vstiago.github.io/saude-br/plano-saude/", kw: "plano saude ans reajuste anual 5 11 faixa etaria rn 563 consu 6 tema 1016" },
  { portal: "saude", title: "Prazos Máximos e Rol ANS (TUSS / DUT)", url: "https://vstiago.github.io/saude-br/prazos-rol-ans/", kw: "prazos atendimento negativa cobertura rn 566 rn 623 rol ans tuss dut adi 7265" },
  { portal: "saude", title: "Carências e Portabilidade de Planos (ANS)", url: "https://vstiago.github.io/saude-br/carencias-portabilidade-ans/", kw: "carencia portabilidade plano saude rn 438 rn 585 lei 9656" },
  { portal: "saude", title: "Reembolso em Planos de Saúde (ANS)", url: "https://vstiago.github.io/saude-br/reembolso-ans/", kw: "reembolso plano saude integral falta rede urgencia 30 dias ans" },
  { portal: "saude", title: "Coparticipação e Franquia (CONSU 8)", url: "https://vstiago.github.io/saude-br/coparticipacao-ans/", kw: "coparticipacao franquia consu 8 internacao plano saude ans" },
  { portal: "saude", title: "Operadoras ANS (CADOP, IDSS, IGR e NIP)", url: "https://vstiago.github.io/saude-br/operadoras-ans/", kw: "operadora plano saude cadop idss igr nip reclamacao ans" },
  { portal: "saude", title: "Manutenção de Demitido e Aposentado (Arts. 30–31)", url: "https://vstiago.github.io/saude-br/manutencao-demitido-aposentado-ans/", kw: "demitido aposentado plano empresarial arts 30 31 rn 488 tema 989 stj" },
  { portal: "saude", title: "Inadimplência e Rescisão de Plano (RN 593)", url: "https://vstiago.github.io/saude-br/inadimplencia-rescisao-ans/", kw: "inadimplencia atraso cancelamento plano rn 593 60 dias 50 dia tema 1082 stj" },
  { portal: "saude", title: "Cancelamento Imediato de Plano (RN 561)", url: "https://vstiago.github.io/saude-br/cancelamento-plano-ans/", kw: "cancelamento plano saude imediato rn 561 comprovante 10 dias uteis" },
  { portal: "saude", title: "Inclusão de Recém-Nascido e Adotivo (30 dias)", url: "https://vstiago.github.io/saude-br/inclusao-dependente-ans/", kw: "inclusao dependente recem nascido adotivo 30 dias carencia titular ans" },
  { portal: "saude", title: "Urgência e Emergência em Carência (CONSU 13)", url: "https://vstiago.github.io/saude-br/urgencia-carencia-ans/", kw: "urgencia emergencia carencia cpt 24h 12h consu 13 sumula 597 stj" },
  { portal: "saude", title: "Descredenciamento Hospitalar (RN 585)", url: "https://vstiago.github.io/saude-br/descredenciamento-hospitalar-ans/", kw: "descredenciamento hospital art 17 rn 585 aviso 30 dias portabilidade especial 180 dias" },
  { portal: "saude", title: "Prazos da Oncologia no SUS (30/60 dias)", url: "https://vstiago.github.io/saude-br/oncologia-prazos/", kw: "oncologia cancer 30 dias 60 dias lei 13896 lei 12732 cacon unacon" },
  { portal: "saude", title: "Direito a Acompanhante (Lei 14.737)", url: "https://vstiago.github.io/saude-br/direito-acompanhante/", kw: "acompanhante lei 14737 sedacao parto eca idoso lbi sus hospital" },
  { portal: "saude", title: "Filas de Regulação SUS e Transparência", url: "https://vstiago.github.io/saude-br/filas-regulacao/", kw: "fila regulacao sus transparencia lai ouvsus 136 pmae oncologia" },
  { portal: "saude", title: "Acesso ao Prontuário Médico (LGPD / 20 anos)", url: "https://vstiago.github.io/saude-br/acesso-prontuario/", kw: "prontuario medico copia lgpd 15 dias 20 anos lei 13787 cfm 1821" },
  { portal: "saude", title: "Gerador de Requerimentos Administrativos", url: "https://vstiago.github.io/saude-br/requerimentos/", kw: "requerimento minuta negativa rn 623 nip ans prontuario falta remedio tfd" },
  // campo-br (26)
  { portal: "campo", title: "Raio-X do Produtor Rural (Diagnóstico Completo)", url: "https://vstiago.github.io/campo-br/raio-x/", kw: "raio-x produtor rural agricultura familiar medio modulo fiscal diagnostico caf pronaf funrural reforma zarc itr" },
  { portal: "campo", title: "ZARC 2026/27 — Janela de Plantio & Risco Climático", url: "https://vstiago.github.io/campo-br/zarc/", kw: "zarc zoneamento agricola risco climatico decendio ad1 ad6 solo plantio safra 2026 2027 proagro psr mapa s2id siszarc cultivares" },
  { portal: "campo", title: "FUNRURAL 2027 (Comercialização vs. Folha)", url: "https://vstiago.github.io/campo-br/funrural/", kw: "funrural senar rat fap comercializacao folha opcao irretratavel fevereiro 2027 segurado especial lc 224 lc 239" },
  { portal: "campo", title: "Reforma Tributária Rural (LC 214/2025)", url: "https://vstiago.github.io/campo-br/reforma-rural/", kw: "reforma tributaria rural cbs ibs lc 214 3600000 3.6 milhoes credito presumido art 168 cnpj tecnico redutor 60" },
  { portal: "campo", title: "Plano Safra 2026/27 & PROAGRO", url: "https://vstiago.github.io/campo-br/credito-safra/", kw: "plano safra 2026 2027 pronaf pronamp renovagro pca moderfrota sac price carencia proagro sisser psr seguro rural" },
  { portal: "campo", title: "Garantia-Safra (Gatilho 40%)", url: "https://vstiago.github.io/campo-br/garantia-safra/", kw: "garantia safra 40 sudene semiarido seca perda safra agricultura familiar caf lei 15236" },
  { portal: "campo", title: "Terra, ITR, VTN 2026 & Código Florestal", url: "https://vstiago.github.io/campo-br/terra-itr/", kw: "itr terra nua vtn 2026 vtnt rfb sipt grau utilizacao pequena gleba modulo fiscal incra reserva legal app car bioma amazonia cerrado" },
  { portal: "campo", title: "IRPF Atividade Rural & LCDPR", url: "https://vstiago.github.io/campo-br/irpf-lcdpr/", kw: "irpf atividade rural lcdpr 4.8 milhoes livro caixa resultado real arbitramento 20 prejuizo compensavel lei 8023" },
  { portal: "campo", title: "Calendário Rural 2027 (.ics)", url: "https://vstiago.github.io/campo-br/calendario-campo/", kw: "calendario rural ics rfc 5545 funrural 19 fevereiro lcdpr itr ditr esocial cbs ibs garantia safra prazo" },
  { portal: "campo", title: "Segurado Especial INSS (Previdência Rural)", url: "https://vstiago.github.io/campo-br/segurado-especial/", kw: "segurado especial inss aposentadoria rural 60 55 4 modulos fiscais regime economia familiar caf pronaf paa" },
  { portal: "campo", title: "Trabalho Rural (Lei nº 5.889/1973)", url: "https://vstiago.github.io/campo-br/trabalho-rural/", kw: "trabalho rural lei 5889 adicional noturno 25 contrato safra indenizacao ferias 13 moradia alimentacao" },
  { portal: "campo", title: "PNAE 45% & PAA — Compras Públicas Rurais", url: "https://vstiago.github.io/campo-br/compras-publicas/", kw: "pnae 45 paa compras publicas chamada publica agricultura familiar merenda escolar organicos agroecologicos pncp" },
  { portal: "campo", title: "PGPM & PGPAF — Bônus PRONAF e Preços Mínimos", url: "https://vstiago.github.io/campo-br/pgpm-pgpaf/", kw: "pgpm pgpaf bonus desconto pronaf portaria 380 2026 preco minimo mapa conab cesta produtos 5000 2000 oeste bahia" },
  { portal: "campo", title: "Contratos Agrários (Arrendamento & Parceria)", url: "https://vstiago.github.io/campo-br/contratos-agrarios/", kw: "contratos agrarios arrendamento parceria estatuto da terra art 96 dec 59566 prazo minimo notificacao 6 meses ics falsa parceria" },
  { portal: "campo", title: "Comparador PF vs. PJ Rural 2027", url: "https://vstiago.github.io/campo-br/pf-vs-pj-rural/", kw: "pf pj rural lucro real presumido lc 224 lei 15270 dividendos 50000 irrf 10 pro labore funrural reforma tributaria 2027" },
  { portal: "campo", title: "Renegociação & Prorrogação de Crédito Rural", url: "https://vstiago.github.io/campo-br/renegociacao-credito/", kw: "renegociacao prorrogacao credito rural mcr 2-6-4 sumula 298 stj res cmn 5315 lei 15577 5360 sac price s2id" },
  { portal: "campo", title: "Conferência de Romaneio & Desconto de Grãos", url: "https://vstiago.github.io/campo-br/romaneio-graos/", kw: "romaneio graos balanca desconto umidade impureza avariados quebra tecnica soja milho arroz feijao trigo in mapa" },
  { portal: "campo", title: "Lotação de Pastagem (UA/ha) & ITR", url: "https://vstiago.github.io/campo-br/pecuaria/", kw: "pecuaria pastagem ua unidade animal lotacao minima itr in srf 256 gado grau utilizacao" },
  { portal: "campo", title: "Boi Gordo — Arrobas & Margem", url: "https://vstiago.github.io/campo-br/boi-gordo/", kw: "boi gordo arroba rendimento carcaca pecuaria corte margem confinamento" },
  { portal: "campo", title: "Pecuária Leiteira — Margem & Equilíbrio", url: "https://vstiago.github.io/campo-br/pecuaria-leite/", kw: "pecuaria leiteira leite margem litro ponto equilibrio rebanho vaca" },
  { portal: "campo", title: "Calagem de Solo (IAC & 5ª Aproximação)", url: "https://vstiago.github.io/campo-br/calagem/", kw: "calagem solo calcario saturacao bases ctc prnt iac 5 aproximacao acidez" },
  { portal: "campo", title: "Taxa de Semeadura & População", url: "https://vstiago.github.io/campo-br/semeadura/", kw: "semeadura populacao plantas pms germinacao pureza sementes hectare metro linear" },
  { portal: "campo", title: "Calibração Hidráulica de Pulverizador", url: "https://vstiago.github.io/campo-br/calibracao-pulverizador/", kw: "calibracao pulverizador calda bico vazao pressao taxa aplicacao lei 14785" },
  { portal: "campo", title: "Medidas Agrárias Regionais", url: "https://vstiago.github.io/campo-br/medidas-agrarias/", kw: "medidas agrarias alqueire paulista mineiro baiano tarefa sesmaria hectare saca arroba conversao" },
  { portal: "campo", title: "Energia Elétrica Rural & Irrigação (TUSD+TE)", url: "https://vstiago.github.io/campo-br/energia-irrigacao/", kw: "energia eletrica rural irrigacao aquicultura desconto 60 70 80 90 tusd te aneel 1000 lei 15235 mme 137 2026 payback automacao" },
  { portal: "campo", title: "Janela de Pulverização 72h (Delta-T & Clima)", url: "https://vstiago.github.io/campo-br/delta-t-clima/", kw: "delta-t pulverizacao clima 72h bulbo umido stull vento chuva open-meteo centroide ibge embrapa fao" },
  // atlas-risco-br (4)
  { portal: "atlas", title: "Mapa Interativo de Risco Climático", url: "https://vstiago.github.io/atlas-risco-br/", kw: "atlas risco climatico desastres mapa cep municipio" },
  { portal: "atlas", title: "Enchentes, Alagamentos e Deslizamentos", url: "https://vstiago.github.io/atlas-risco-br/#alagamento", kw: "mapa alagamento inundacao chuva deslizamento encosta barragem cep bairro" },
  { portal: "atlas", title: "Ondas de Calor, Seca e Queimadas", url: "https://vstiago.github.io/atlas-risco-br/#calor", kw: "ilhas calor tempestade seca queimadas inmet cemaden defesa civil 199 alerta extremo alerta severo 40199 onda de calor" },
  { portal: "atlas", title: "27 Capitais, 5.573 Municípios, Escolas e UBS", url: "https://vstiago.github.io/atlas-risco-br/#cidades", kw: "capitais municipios decretos emergencia postos saude escolas risco 2050" },
];

initEcoPrefs({
  cycle: "tri",
  themeButton: document.getElementById("theme-toggle"),
  fontDecBtn: document.getElementById("btn-font-dec"),
  fontResetBtn: document.getElementById("btn-font-reset"),
  fontIncBtn: document.getElementById("btn-font-inc"),
});

createCommandPalette({
  items: UNIFIED_TOPICS.map((t) => ({
    id: t.url,
    title: t.title,
    category: PORTAL_LABELS[t.portal] || t.portal,
    keywords: t.kw,
    url: t.url,
  })),
  triggerEl: document.getElementById("btn-cmd-palette"),
  placeholder: "Buscar ferramenta ou assunto em todo o Ecossistema BR...",
});

/**
 * @returns {Promise<void>}
 */
async function hydrateFromEcosystemRegistry() {
  const hostEl = document.getElementById("eco-microbar-host");
  const utilsEl = document.getElementById("eco-microbar-utils");
  if (!hostEl) return;
  try {
    const resp = await fetch("./vendor/ecobr/ecosystem.json", { cache: "no-cache" });
    if (!resp.ok) return;
    /** @type {EcosystemRegistryPayload} */
    const registry = await resp.json();
    renderEcoMicroBar(hostEl, {
      currentSiteId: "portal",
      registry,
      includeDevLink: true,
      utilsEl,
    });
    const footerNav = document.getElementById("eco-footer-sites");
    if (footerNav && Array.isArray(registry?.sites)) {
      const links = registry.sites
        .filter((s) => s?.url && (s?.navLabel || s?.name))
        .map((s) => {
          const a = document.createElement("a");
          a.href = String(s.url);
          a.textContent = String(s.navLabel || s.name);
          if (s.id === "portal") {
            a.setAttribute("aria-current", "page");
          }
          return a;
        });
      const devLink = document.createElement("a");
      devLink.href = registry.devHubUrl || "https://vstiago.github.io/dev/";
      devLink.textContent = "Dev & MCP";
      links.push(devLink);
      if (links.length > 0) footerNav.replaceChildren(...links);
    }
  } catch {
    // Mantém fallback estático sem erros em navegação local file://
  }
}

hydrateFromEcosystemRegistry();

/**
 * @param {string} value
 * @returns {string}
 */
function normalizeText(value) {
  return normalizeSearchText(value);
}

/** @type {HTMLElement[]} */
const cards = /** @type {HTMLElement[]} */ (
  Array.from(document.querySelectorAll("#cards-grid .citizen-card"))
);
const searchInput = /** @type {HTMLInputElement | null} */ (
  document.getElementById("project-search")
);
const clearSearchBtn = document.getElementById("clear-search");
const resetFiltersBtn = document.getElementById("reset-filters");
const unifiedResultsEl = document.getElementById("unified-search-results");
const emptyState = document.getElementById("empty-state");
const resultsStatus = document.getElementById("results-status");
let showAllUnified = false;

/**
 * @param {string[]} words
 * @param {string} text
 * @param {string} term
 * @param {string} compactQuery
 * @param {number} exactBonus
 * @param {number} prefixBonus
 * @param {number} substrBonus
 * @returns {number}
 */
function scoreTermWords(words, text, term, compactQuery, exactBonus, prefixBonus, substrBonus) {
  let best = 0;
  for (let i = 0; i < words.length; i += 1) {
    const w = words[i];
    if (w === term) {
      best = Math.max(best, exactBonus);
      break;
    }
    if (w.indexOf(term) === 0) {
      best = Math.max(best, prefixBonus);
    }
  }
  if (best === 0 && text.indexOf(term) !== -1) {
    best = substrBonus;
  }
  if (best === 0) {
    const compactText = text.replace(/\s+/g, "");
    if (
      compactText.indexOf(term) !== -1 ||
      (compactQuery && compactText.indexOf(compactQuery) !== -1)
    ) {
      best = substrBonus;
    }
  }
  return best;
}

/**
 * @param {string} query
 * @returns {UnifiedTopic[]}
 */
function findUnifiedTopics(query) {
  if (!query) return [];
  const terms = query.split(/\s+/).filter(Boolean);
  const compactQuery = terms.join("");
  /** @type {Array<{ item: UnifiedTopic, score: number }>} */
  const scored = [];
  for (const item of UNIFIED_TOPICS) {
    const normTitle = normalizeText(item.title);
    const normKw = normalizeText(item.kw);
    const normPortal = normalizeText(PORTAL_LABELS[item.portal] || item.portal);
    const titleWords = normTitle.split(/\s+/).filter(Boolean);
    const kwWords = normKw.split(/\s+/).filter(Boolean);
    const portalWords = normPortal.split(/\s+/).filter(Boolean);

    let totalScore = 0;
    const matchedAll = terms.every((t) => {
      const sTitle = scoreTermWords(titleWords, normTitle, t, compactQuery, 12, 7, 2);
      const sKw = scoreTermWords(kwWords, normKw, t, compactQuery, 8, 5, 2);
      const sPortal = scoreTermWords(portalWords, normPortal, t, compactQuery, 4, 2, 1);
      const termBest = Math.max(sTitle, sKw, sPortal);
      totalScore += sTitle * 2 + sKw + sPortal;
      return termBest > 0;
    });
    if (!matchedAll) continue;

    if (normTitle === query || normTitle.indexOf(`${query} `) === 0) {
      totalScore += 10;
    } else if (
      ` ${normTitle} `.indexOf(` ${query} `) !== -1 ||
      ` ${normTitle}`.indexOf(` ${query}`) !== -1
    ) {
      totalScore += 5;
    }
    if (terms.length >= 2 && compactQuery) {
      if (titleWords.indexOf(compactQuery) !== -1) {
        totalScore += 60;
      } else if (normTitle.replace(/\s+/g, "").indexOf(compactQuery) !== -1) {
        totalScore += 12;
      }
      if (kwWords.indexOf(compactQuery) !== -1) {
        totalScore += 30;
      }
    }
    scored.push({ item, score: totalScore });
  }
  scored.sort((a, b) => b.score - a.score || a.item.title.localeCompare(b.item.title, "pt-BR"));
  return scored.map((entry) => entry.item);
}

/**
 * @param {UnifiedTopic[]} matches
 * @param {string} query
 * @param {boolean} focusExpanded
 * @returns {void}
 */
function renderUnifiedResults(matches, query, focusExpanded) {
  if (!unifiedResultsEl) return;
  if (!query || matches.length === 0) {
    unifiedResultsEl.hidden = true;
    unifiedResultsEl.replaceChildren();
    return;
  }

  const shown = showAllUnified ? matches : matches.slice(0, 8);
  const head = document.createElement("p");
  head.className = "unified-results-head";
  head.textContent =
    matches.length === 1
      ? "1 ferramenta direta encontrada:"
      : matches.length > shown.length
        ? `${shown.length} de ${matches.length} ferramentas encontradas:`
        : `${matches.length} ferramentas diretas encontradas:`;

  const grid = document.createElement("div");
  grid.className = "unified-grid";

  for (const topic of shown) {
    const link = document.createElement("a");
    link.className = "unified-item";
    link.href = topic.url;

    const titleSpan = document.createElement("span");
    titleSpan.textContent = `${topic.title} →`;

    const tagSpan = document.createElement("span");
    tagSpan.className = "unified-portal-tag";
    tagSpan.setAttribute("data-portal", topic.portal);
    tagSpan.textContent = PORTAL_LABELS[topic.portal] || topic.portal;

    link.appendChild(titleSpan);
    link.appendChild(tagSpan);
    grid.appendChild(link);
  }

  /** @type {HTMLElement[]} */
  const nodes = [head, grid];
  if (matches.length > 8 && !showAllUnified) {
    const moreWrap = document.createElement("div");
    moreWrap.className = "unified-more-wrap";
    const moreBtn = document.createElement("button");
    moreBtn.type = "button";
    moreBtn.className = "btn btn-sm";
    moreBtn.id = "btn-show-all-topics";
    moreBtn.textContent = `Mostrar todas (${matches.length})`;
    moreBtn.addEventListener("click", () => {
      showAllUnified = true;
      renderUnifiedResults(matches, query, true);
    });
    moreWrap.appendChild(moreBtn);
    nodes.push(moreWrap);
  }

  unifiedResultsEl.replaceChildren(...nodes);
  unifiedResultsEl.hidden = false;
  const ninth = /** @type {HTMLElement | undefined} */ (grid.children[8]);
  if (focusExpanded && ninth) {
    ninth.focus?.();
  }
}

/**
 * @returns {void}
 */
function applyFilters() {
  const query = normalizeText((searchInput && searchInput.value ? searchInput.value : "").trim());
  if (clearSearchBtn) {
    clearSearchBtn.hidden = query.length === 0;
  }

  const matchedTopics = findUnifiedTopics(query);
  renderUnifiedResults(matchedTopics, query, false);

  /** @type {Record<string, boolean>} */
  const matchedPortals = {};
  for (const t of matchedTopics) {
    matchedPortals[t.portal] = true;
  }

  const terms = query ? query.split(/\s+/).filter(Boolean) : [];
  let visibleCount = 0;
  for (const card of cards) {
    const portalKey = card.getAttribute("data-portal") || "";
    const haystack = normalizeText(
      `${card.getAttribute("data-keywords") || ""} ${card.textContent || ""}`,
    );
    const compactHaystack = haystack.replace(/\s+/g, "");
    const matchCardText =
      terms.length === 0 ||
      terms.every((t) => haystack.indexOf(t) !== -1 || compactHaystack.indexOf(t) !== -1);
    const show = terms.length === 0 || matchCardText || Boolean(matchedPortals[portalKey]);
    card.hidden = !show;
    if (show) visibleCount += 1;
  }

  if (emptyState) {
    emptyState.hidden = visibleCount > 0 || matchedTopics.length > 0;
  }
  if (resultsStatus) {
    const portalLabel = visibleCount === 1 ? "1 portal" : `${visibleCount} portais`;
    if (!query) {
      resultsStatus.textContent =
        visibleCount === 1
          ? "Exibindo 1 portal gratuito"
          : `Exibindo ${visibleCount} portais gratuitos`;
    } else if (visibleCount === 0 && matchedTopics.length === 0) {
      resultsStatus.textContent = "Nenhum assunto encontrado para essa busca";
    } else if (matchedTopics.length === 0 && visibleCount > 0) {
      resultsStatus.textContent = `Exibindo ${portalLabel}`;
    } else {
      const toolLabel =
        matchedTopics.length === 1 ? "1 ferramenta" : `${matchedTopics.length} ferramentas`;
      resultsStatus.textContent = `${toolLabel} e ${portalLabel}`;
    }
  }
}

if (searchInput) {
  searchInput.addEventListener("input", () => {
    showAllUnified = false;
    applyFilters();
  });
}

bindHubSearchShortcuts(searchInput, {
  clearBtn: clearSearchBtn,
  onClear: () => {
    showAllUnified = false;
    applyFilters();
  },
});

if (resetFiltersBtn) {
  resetFiltersBtn.addEventListener("click", () => {
    showAllUnified = false;
    if (searchInput) {
      searchInput.value = "";
      searchInput.focus();
    }
    applyFilters();
  });
}

applyFilters();
