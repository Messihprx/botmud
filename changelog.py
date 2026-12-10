VERSION = "3.0"

CHANGELOGS = [
    {
        "version": "v3.0",
        "emoji": "🎉",
        "changes": [
            "**Restrição de cargos nos eventos:** parâmetro `cargos` no `/evento criar` e `/evento editar` permite definir quais cargos podem participar do evento. Se deixar vazio, qualquer pessoa do servidor pode entrar (sem restrição).",
            "**Sistema de eventos concluído:** `/evento criar`, `/evento editar`, `/evento encerrar`, `/evento sortear`, `/evento cancelar`, `/evento excluir`, `/evento info`, `/evento participantes`, `/evento resultado`, `/evento resultados`, `/evento listar` e `/evento help`.",
            "**Sorteio e pareamento:** o tipo `sorteio` escolhe vencedores (rifa, giveaway) e o tipo `pareamento` entrega uma pessoa para cada inscrito em segredo, por DM — serve para amigo oculto, troca de presentes ou duplas.",
            "**Tudo configurável:** nome, descrição, prazo (`5d`, `12h` ou `20/12 18:00`), prêmio, quantidade de vencedores, imagem e modo recíproco (A↔B).",
            "**Resultado privado e persistente:** os resultados ficam salvos no Supabase, sobrevivem a reinícios e podem ser consultados de novo com `/evento resultado` (útil para quem está com DM fechada).",
            "**Anúncio com botão Participar/Sair:** o anúncio mostra a contagem de inscritos e, se houver restrição de cargo, apenas os cargos permitidos podem entrar.",
        ]
    },
    {
        "version": "v2.12",
        "emoji": "🛠️",
        "changes": [
            "**Resumo com contexto de resposta:** o `=resumo` agora identifica quando uma mensagem está respondendo outra (mesmo que esteja bem acima no log) e mostra a mensagem citada para a IA não confundir o assunto.",
            "**`=pergunta` mais zoeiro e sem sermão:** provocações como 'vc é gay' agora são respondidas no deboche ('eu não, mas você já não sei 😏'), sem discurso defensivo e sem fugir do assunto.",
            "**Sem papo de bastidor:** a IA não fala mais que 'não encontrou contexto', que 'não é oficial' ou que algo está fora do histórico. Se não souber de alguém, improvisa uma zoeira com o nome/apelido.",
            "**Criador tratado como pai:** o criador da IA é reconhecido pelo ID e tratado como 'pai' quando aparece na pergunta, nas mensagens do canal ou conversando com o bot.",
            "**Sem resposta técnica:** a IA não fala mais de NVIDIA, modelo de linguagem, treinamento ou que é um bot. Se escapar, o bot detecta e gera a resposta de novo automaticamente.",
            "**Variação no insulto/elogio:** o nome da pessoa agora aparece só às vezes nas respostas do `=insulto` e do `=elogio`, e a menção pode vir no início, no meio ou no fim da mensagem.",
            "**Changelog restrito:** o comando `=changelog` agora só pode ser usado pelo dono do bot."
        ]
    },
    {
        "version": "v2.11",
        "emoji": "💬",
        "changes": [
            "**Novo comando `=pergunta`:** A IA responde QUALQUER pergunta (conhecimentos gerais, matemática, programação, conselhos, etc.) e, quando a pergunta for sobre o servidor, usa o contexto dele (nome, descrição, dono, membros, canais, cargos, tópico e as últimas mensagens do canal).",
            "**Tom zueiro:** as respostas do `=pergunta` agora saem no estilo resenha, com gírias, meme e deboche leve, sem perder a precisão.",
            "**Resposta a mensagens:** você também pode responder uma mensagem com `=pergunta` (sem digitar texto) que o bot usa a mensagem respondida como pergunta.",
            "**Anti-alucinação:** a IA é instruída a não inventar dados do servidor e a avisar quando a resposta sobre o servidor não for oficial.",
            "**Menu de ajuda atualizado:** o `=help` agora lista o comando `=pergunta`."
        ]
    },
    {
        "version": "v2.10",
        "emoji": "🔥",
        "changes": [
            "**Novo comando de elogio:** `=elogio @membro` gera um elogio sincero, criativo e caprichado sobre a pessoa marcada, usando a IA.",
            "**Insulto turbinado:** O `=insulto @membro` agora solta roasts bem mais pesados, ácidos e sem dó, com palavrões e comparações humilhantes (sem discurso de ódio nem ataque a características protegidas).",
            "**Menu de ajuda atualizado:** O `=help` agora lista os comandos `=insulto` e `=elogio` com as novas descrições."
        ]
    },
    {
        "version": "v2.9",
        "emoji": "🤖",
        "changes": [
            "**Cadastro manual da IA:** Novo comando `/ia_cadastrar` (apenas o dono) abre um formulário com Base URL, chave da API e modelo. Aceita NVIDIA, OpenAI, Groq, DeepSeek e qualquer provedor compatível — a chave nunca aparece no chat.",
            "**Comando para testar a IA:** `=ia_teste` faz uma chamada real e mostra modelo, provedor e latência (ou o erro exato). `=ia_info` mostra a IA cadastrada com a chave protegida.",
            "**Aniversários usando a IA:** As mensagens de parabéns e do aviso de aniversário passam a ser geradas pela IA cadastrada, com texto fixo de reserva caso a IA falhe.",
            "**Segurança:** a chave da IA hardcoded foi removida do código e passa a ficar só no banco.",
            "**Correção no deploy:** dependências do Discloud ajustadas para o build passar (Pillow e pacotes de compilação)."
        ]
    },
    {
        "version": "v2.8.4",
        "emoji": "🔧",
        "changes": [
            "**Correção de dados duplicados no recrutamento:** O campo `recruiter_name` era salvo como texto fixo nas fichas, causando nomes desatualizados. Agora o nome do recrutador é obtido automaticamente via JOIN com a tabela de recrutadores.",
            "**Admin pode registrar recrutadores para outros:** Comando `/registrarrecrutador` agora aceita marcar um membro para registra-lo (apenas administradores)."
        ]
    },
    {
        "version": "v2.8.3",
        "emoji": "⭐",
        "changes": [
            "**Melhoria na ficha de recrutamento:** Campo DISCORD agora exibe o nick do usuário seguido da menção (`@<id>`), facilitando a identificação do recrutado."
        ]
    },
    {
        "version": "v2.8.2",
        "emoji": "📊",
        "changes": [
            "**NOVO PAINEL DE DADOS (STREAMLIT):**",
            "**Dashboard de Prints:** KPIs (total, aprovadas, recusadas, pendentes e taxa de aprovação), gráficos por status e tipo, evolução temporal, tabela filtrada com exportação CSV e detalhe da print com imagem.",
            "**Dashboard de Membros x Prints:** Compara os membros do servidor com quem enviou ou não prints, permitindo filtrar por cargo para gestão.",
            "**Dashboard de Recrutamento:** Gráficos interativos (pizza, barras e linha) por gênero, plataforma, recrutador e evolução mensal, além de filtros dinâmicos.",
            "**Comando /painel:** Administradores podem obter o link de acesso ao painel de dados.",
            "**Registro de Recrutadores:** Comando /registrarrecrutador para cadastrar seu nome. Fichas, tabelas e exportações passam a exibir o nome do recrutador (ou 'Sem registro').",
            "**Verificação automática:** Ao registrar um recrutador, as fichas existentes dele são atualizadas automaticamente com o nome."
        ]
    },
     {
            "version": "v2.8.1",
            "emoji": "✨",
            "changes": [
                "**Atualização na funcionalidade de prints:** Embed melhorada de marcação de usuários.",
                "**Melhoria embed de quem aprovou:** Embed melhorada de marcação do adm responsável pela aprovação.",
                "**Config de cargos:** Adm pode configurar os cargos que podem ser concedidos ao aprovar prints."
            ]
        },
    {
        "version": "v2.8",
        "emoji": "📅",
        "changes": [
            "**NOVO SISTEMA DE PRINTS:**",
            "**Comando /print:** Agora os usuários podem enviar prints de conquistas, escolhendo o tipo (por elo ou por gema). A print fica salva para análise dos administradores.",
            "**Gestão para administradores:** Comando /prints para analisar as prints pendentes, aprovar ou recusar. Ao aprovar uma print por elo, o admin escolhe o cargo a ser concedido. Prints por gema são apenas aprovadas, sem concessão de cargo.",
            "**Recusa com motivo:** Se a print for recusada, o admin escreve o motivo e o usuário recebe o aviso no canal configurado.",
            "**Configuração flexível:** Comandos /setprintcanal, /addprintrole, /remprintrole e /printroles para configurar o canal de prints e os cargos elegíveis.",
            "**Limite diário por usuário:** Agora cada usuário tem um limite diário de envios de prints (configurável com /printlimite) para evitar spam.",
            "**Histórico de análise:** Os administradores podem consultar prints aprovadas e recusadas com o /prints (filtro por status)."
        ]
    },
    {
        "version": "v2.7.1",
        "emoji": "📅",
        "changes": [
            "**Melhoria na criação de parcerias:** Agora a tag pode ter até 6 caracteres, e o que você digitar nela é mantido do jeito que foi escrito, sem alterar para maiúsculo. O limite do nome do clã também foi ajustado."
        ]
    },
    {
        "version": "v2.7",
        "emoji": "📅",
        "changes": [
            "**Atualização no filtro de pesquisa:** Agora o comando /tab possui filtro pra puxar somente quem recrutou de uma certa pessoa.",
            "**Filtro de mês no /tab:** Agora o /tab possui um novo filtro pra filtrar por mês, quantos recrutados foram daquele mês, e também é possível ver o ranking por mês."
        ]
    },
    {
        "version": "v2.6.1",
        "emoji": "📅",
        "changes": [
            "**Correção no comando ficha:** Agora o comando ficha também funciona com o nick do Roblox."
        ]
    },
    {
        "version": "v2.6",
        "emoji": "📅",
        "changes": [
            "**NOVA ADIÇÃO PRO BOT COM PARCERIAS**",
            "**Comando /addparceria**: Adicionado um comando de barra para criar parcerias com cargos e tags automáticas. Agora é possível criar convites personalizados que, ao serem usados, atribuem um cargo específico e adicionam uma tag ao nome do usuário, facilitando a gestão de parcerias e promoções dentro do servidor."
            "**Comando /listarparcerias**: Adicionado um comando de barra para listar todas as parcerias registradas e suas estatísticas."
            "**Comando /removerparceria**: Adicionado um comando de barra para remover parcerias registradas, permitindo uma gestão mais eficiente das parcerias ativas no servidor."
        ]
    },
    {
        "version": "v2.5.1",
        "emoji": "📅",
        "changes": [
            "**Funcionalidades aprimoradas**",
            "**Comando =niver**: Ajeitado a hora global para dar parabens no momento certo."
            "**Comando hora**: Adicionado uma função para ver a hora atual usando `=botinfo`."
            "**Implementação IA:** Uma IA gera o texto de parabéns para o membro." 
            "**Melhorias e correções:** Correção de bugs do comando =niver e do horário global." 
        ]
    },
    {
        "version": "v2.5",
        "emoji": "📅",
        "changes": [
            "**Novas Funções para o clã**",
            "**Adicionada função de gerenciamento de gema do clã**: Foram criados comandos novos de gerenciamento de banco do clã, agora pode gerenciar as gemas do clã, adicionar, remover, ver extrato e saldo com /banco, /adicionar, /retirar e /extrato." 
            "**Aniversário**: Agora o bot tem uma função de aniversário, onde os usuários podem cadastrar suas datas de nascimento e o bot irá anunciar no canal um dia antes do aniversário do usuário, para que todos possam parabenizar e comemorar juntos! Para cadastrar sua data de nascimento, basta usar o comando `=niver DD/MM ou <dia> <mês>` (exemplo: `=niver 25/12 ou 25 12`)." 
            "**Atualizações futuras:** Ajeitar o comando =niver pra fazer ele dar aniversário pra pessoa no canal específico."     
        ]
    },
    {
        "version": "v2.4.3",
        "emoji": "📅",
        "changes": [
            "**Pequenos ajustes.**",
            "**Correção na marcação de membros na tradução:** Agora, ao traduzir uma mensagem que menciona um usuário, o bot não marca mais o usuário nem nenhuma menção."       
        ]
    },
    {
        "version": "v2.4.2",
        "emoji": "📅",
        "changes": [
            "**Pequenos ajustes.**",
            "**Criação do =langs:** Mostra todos os idiomas disponíveis para tradução.(CUIDADO POIS ENVIA MUITAS EMBEDS POIS HÁ MUITOS IDIOMAS).",
            "**Adicionado bandeiras novas pra ser reagida com a bandeira. (filipinas)"          
        ]
    },
    {
        "version": "v2.4.1",
        "emoji": "📅",
        "changes": [
            "**Pequenas alterações.**",
            "**Alteração no /ficha:** Agora a ficha apaga depois de 60 segundos para evitar poluição de mensagens no canal de recrutamento.",
            "**Alteração no /edit e /delete:** Para monitoramento de ações no servidor, foi adicionado logs para todas as ações de edição e exclusão de fichas."          
        ]
    },
    {
        "version": "v2.4",
        "emoji": "📅",
        "changes": [
            "**Pequenas correções de bugs e funções nos comandos.**",
            "**Correção no /edit:** Os Recrutadores não conseguiam editar a ficha, mesmo sendo deles, bug resolvido",
            "**Limite nos caracteres do recrutamento:** Agora no comando `/rec` o nome do recrutado tem um limite de caracteres para impedir bug de não conseguir trocar o nome."          
        ]
    },
    {
        "version": "v2.3",
        "emoji": "📅",
        "changes": [
            "**Melhoria na tradução:** Agora o bot traduz uma mensagem ao reagir com uma bandeira, e a mensagem de tradução é enviada como resposta à mensagem original, proporcionando uma experiência mais fluida e organizada.",
            "**Correção do setlang:** Agora o setlang após 1 minuto apaga automaticamente a mensagem traduzida.",    
            "**Atualização do Bot com IA:** Agora o bot tem IA imbutido abrindo espaço para novas funcionalidades futuras.",
            "**Criação do comando insulto e resumo:** Comando `=insulto @alguém` para gerar um insulto criativo e engraçado sobre a pessoa marcada, usando a IA. O comando `=resumo` para gerar um resumo engraçado das últimas mensagens do canal, também usando a IA."
            "**Comando gay para zoeiras:** Comando `=gay` para gerar uma mensagem aleatória de um usuário marcado como gay."          
        ]
    },
    {
        "version": "v2.2",
        "emoji": "📅",
        "changes": [
            "**Melhoria no edit:** Ao editar um recrutamento, o bot agora baixa a imagem enviada pelo usuário, faz o upload para o banco de dados. Isso garante que as imagens sejam armazenadas de forma segura e acessível, além de permitir a remoção de imagens antigas para economizar espaço.",
            "**Correção de bugs:** bugs na tradução foram corrigidos.",
            "**Ajuste no changelog:** Atualização do changelog para mudar entre as páginas"         
        ]
    },
    {
        "version": "v2.1",
        "emoji": "📅",
        "changes": [
            "**Criação do comando /excel:** Comando `/excel` para gerar uma planilha Excel com todos os recrutamentos.",
            "**Edição do comando recentes pra tab:** O comando `/recentes` foi renomeado para `/tab` para melhor refletir sua funcionalidade de mostrar os recrutamentos mais recentes em formato de tabela.",
            "**Melhoria ao terminar registro:** Ao finalizar um registro, o bot agora envia o ID de recrutamento criado para o canal de recrutamento, facilitando a referência e acompanhamento dos recrutamentos.",
            "**Criação do delete:** Comando `/delete` para excluir fichas dee recrutamento.",
            "**Criação do ranking de recrutadores:** Implementação de um sistema de ranking para os recrutadores, baseado no número de recrutamentos realizados, incentivando a participação e engajamento da comunidade.",
            "**Correção de bugs e melhorias técnicas:** Pequenas correções e melhorias de desempenho para garantir uma experiência mais fluida e estável."
        ]
    },
    {
        "version": "v2.0",
        "emoji": "📅",
        "changes": [
            "**Criação do comando /rec:** Comando `/rec` para automatizar recrutamento de novos membros.",
            "**Criação do comando /ficha:** Comando `/ficha` para mostrar detalhes do recrutamento.",
            "**Criação do comando /edit:** Comando `/edit` para editar informações do recrutamento.",
            "**Criação dos recentes:** Comando `/recentes` para mostrar os recrutamentos mais recentes.",
            "**Atualização do funcionamento do bot:** O bot foi ajustado para suportar mais comandos e funcionalidades, além de melhorias de desempenho e estabilidade.",
            "**Correção de bugs:** Pequenas correções e melhorias de desempenho."
            "**Melhoria no banco de dados:** Adição de novas tabelas e campos para suportar as novas funcionalidades de recrutamento."
            
        ]
    },
    {
        "version": "v1.5.1",
        "emoji": "📅",
        "changes": [
            "**Criação do perfil:** Comando `=profile` para mostrar informações do usuário.",
            "**Melhoria no Top:** Agora o comando `=top` mostra o XP (número de traduções) de cada usuário e marcando o usuário com mais XP.",
            "**Retirada do Original no translate:** Removido o texto original da mensagem traduzida do comando `=translate` para uma experiência mais limpa.",
            "**Criação do =addlang:** Comando `=addlang` para adicionar UM novo idioma para traduzir.",
            "**Criação do =removelang:** Comando `=removelang` para remover UM idioma da lista de idiomas para traduzir.",
            "**Correção de bugs:** correção do setlang para adms."
        ]
    },
    {
        "version": "v1.5.0",
        "emoji": "📅",
        "changes": [
            "**Criação do top:** Comando `=top` para mostrar os usuários com mais traduções.",
            "**Futuramente:** Planejamento de novas funcionalidades e melhorias contínuas relacionadas a perfil.",
        ]
    },
    {
        "version": "v1.4",
        "emoji": "📅",
        "changes": [
            "**Retirada do Original:** Removido o texto original da mensagem traduzida para uma experiência mais limpa.",
            "**Implementação do /translate:** Comando slash `/translate` para traduzir textos de forma privada.",
        ]
    },
    {
        "version": "v1.3",
        "emoji": "📅",
        "changes": [
            "**Tradução por Resposta:** Agora basta responder a uma mensagem com `=translate <idioma>`.",
            "**Tradução Rápida:** Tradução automática de mensagens com `=translate <idioma> <texto>`.",
            "**Estatísticas Globais:** Comando `=botinfo` agora mostra o total histórico de traduções.",
            "**Persistência Infinita:** Integração total com Backend para salvar dados.",
            "**Criação do help:** Comando `=help` para mostrar o menu de comandos do bot.",
            "**Criação do Changelog:** Comando `=changelog` para mostrar o histórico de atualizações do bot."
        ]
    },
    {
        "version": "v1.2",
        "emoji": "📅",
        "changes": [
            "**Segurança:** Sistema de detecção de permissões para ADMs.",
            "**Filtros de Chat:** Bot ignora stickers e emojis customizados.",
            "**Tratamento de Erros:** Mensagens explicativas em caso de falha."
        ]
    },
    {
        "version": "v1.1",
        "emoji": "📅",
        "changes": [
            "**Segurança:** Pequenos ajustes e correção de bugs."
        ]
    },
    {
        "version": "v1.0",
        "emoji": "📅",
        "changes": [
            "**Lançamento:** Funções básicas de tradução automática e comando `=setlang`.",
            "**Multi-idioma:** Suporte para mais de 50 idiomas."
        ]
    }
]