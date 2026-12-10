"""
Sistema genérico de eventos com inscrição por botão.

Dois tipos prontos:
  • sorteio     — escolhe N vencedores entre os inscritos (rifa, giveaway, prêmio).
  • pareamento  — cada inscrito recebe outro inscrito em segredo
                  (amigo oculto, troca de presentes, duplas).

A ideia é não amarrar nada a "amigo oculto": nome, descrição, prêmio, prazo,
imagem e até o tipo são configuráveis na hora de criar. O resultado fica no
banco, então sobrevive a reinícios do bot.

Banco (ver migracao_eventos.sql):
  events             — o evento e a mensagem de anúncio
  event_participants — quem clicou para participar
  event_results      — o resultado do sorteio (privado no pareamento)

Para criar um tipo novo no futuro:
  1. adicione a entrada em TIPOS;
  2. adicione a opção no comando /evento criar;
  3. escreva uma função de sorteio e registre em DRAW_STRATEGIES.
"""

import asyncio
import random
import re
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

BR_TZ = timezone(timedelta(hours=-3))
RNG = random.SystemRandom()

MAX_VENCEDORES = 50
POR_EMBED = 20

TIPOS = {
    "sorteio": {
        "emoji": "🎟️",
        "nome": "Sorteio",
        "descricao_padrao": (
            "Clique no botão abaixo para participar.\n"
            "Os vencedores serão sorteados entre todos os inscritos."
        ),
    },
    "pareamento": {
        "emoji": "🎁",
        "nome": "Pareamento",
        "descricao_padrao": (
            "Clique no botão abaixo para participar.\n"
            "Cada inscrito receberá outro inscrito em segredo, por mensagem privada."
        ),
    },
}

STATUS_INFO = {
    "aberto": ("🟢", "Inscrições abertas", 0x2ECC71),
    "encerrado": ("🟡", "Inscrições encerradas", 0xF1C40F),
    "sorteado": ("🔵", "Sorteio realizado", 0x3498DB),
    "cancelado": ("🔴", "Cancelado", 0xE74C3C),
}

MINIMO_PARTICIPANTES = {"sorteio": 1, "pareamento": 2}

UNIDADES = {
    "d": "days", "dia": "days", "dias": "days",
    "h": "hours", "hora": "hours", "horas": "hours",
    "m": "minutes", "min": "minutes", "mins": "minutes",
    "minuto": "minutes", "minutos": "minutes",
}

_FORMATOS_DATA = (
    "%d/%m/%Y %H:%M",
    "%d/%m %H:%M",
    "%d/%m/%Y",
    "%d/%m",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def agora() -> datetime:
    return datetime.now(timezone.utc)


def parse_dt(valor) -> datetime | None:
    """Converte timestamptz vindo do Supabase em datetime com timezone."""
    if not valor:
        return None
    if isinstance(valor, datetime):
        return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(str(valor).replace("Z", "+00:00"))


def ts(dt: datetime, estilo: str = "f") -> str:
    return f"<t:{int(dt.timestamp())}:{estilo}>"


def id_curto(evento: dict) -> str:
    return str(evento.get("id", ""))[:8]


def parse_quando(texto: str) -> datetime:
    """
    Aceita duração ("5d", "12h", "30m", "1h30m", "5 dias") ou data
    ("20/12 18:00", "20/12/2026", "2026-12-20 18:00"). Retorna em UTC.
    Datas sem ano são interpretadas no fuso de Brasília (UTC-3).
    """
    texto = (texto or "").strip()
    if not texto:
        raise ValueError("Informe quando o evento encerra (ex: `5d`, `12h` ou `20/12 18:00`).")

    # Duração relativa
    pedacos = re.findall(r"(\d+)\s*([a-zA-ZÀ-ÿ]+)", texto)
    if pedacos and all(unidade.lower() in UNIDADES for _, unidade in pedacos):
        if re.fullmatch(r"[\d\sA-Za-zÀ-ÿ]+", texto):
            delta = timedelta()
            for quantidade, unidade in pedacos:
                delta += timedelta(**{UNIDADES[unidade.lower()]: int(quantidade)})
            if delta <= timedelta(0):
                raise ValueError("A duração precisa ser maior que zero.")
            return agora() + delta

    # Data absoluta
    limpo = re.sub(r"\s+(às|as)\s+", " ", texto, flags=re.IGNORECASE).strip()
    for formato in _FORMATOS_DATA:
        try:
            data = datetime.strptime(limpo, formato)
        except ValueError:
            continue

        sem_ano = "%Y" not in formato
        if sem_ano:
            try:
                data = data.replace(year=agora().year)
            except ValueError:
                pass

        data = data.replace(tzinfo=BR_TZ)
        if data <= agora() and sem_ano:
            try:
                data = data.replace(year=data.year + 1)
            except ValueError:
                pass
        if data <= agora():
            raise ValueError("Essa data já passou. Escolha uma data no futuro.")
        return data.astimezone(timezone.utc)

    raise ValueError(
        "Não entendi a data. Use uma duração (`5d`, `12h`, `30m`) "
        "ou uma data (`20/12 18:00`)."
    )


def linha_resultado(evento, user_id, target_id=None, position=None, prize=None) -> dict:
    return {
        "event_id": evento["id"],
        "user_id": str(user_id),
        "target_id": str(target_id) if target_id else None,
        "position": position,
        "prize": prize,
    }


# ---------------------------------------------------------------------------
# Estratégias de sorteio (registre novos tipos aqui)
# ---------------------------------------------------------------------------

def sortear_vencedores(evento, participantes):
    config = evento.get("config") or {}
    quantidade = max(1, min(int(config.get("vencedores") or 1), MAX_VENCEDORES, len(participantes)))
    vencedores = RNG.sample(participantes, quantidade)
    premio = config.get("premio")
    return [
        linha_resultado(evento, p["user_id"], position=i + 1, prize=premio)
        for i, p in enumerate(vencedores)
    ]


def sortear_pareamento(evento, participantes):
    config = evento.get("config") or {}
    ids = [str(p["user_id"]) for p in participantes]

    if config.get("reciproco"):
        if len(ids) % 2 != 0:
            raise ValueError(
                "O modo recíproco precisa de um número **par** de participantes "
                f"(agora há {len(ids)})."
            )
        RNG.shuffle(ids)
        resultados = []
        for a, b in zip(ids[0::2], ids[1::2]):
            resultados.append(linha_resultado(evento, a, target_id=b))
            resultados.append(linha_resultado(evento, b, target_id=a))
        return resultados

    # Sorteio de derangement: ninguém tira a si mesmo e todos são sorteados.
    for _ in range(1000):
        alvos = ids[:]
        RNG.shuffle(alvos)
        if all(a != b for a, b in zip(ids, alvos)):
            return [
                linha_resultado(evento, a, target_id=b)
                for a, b in zip(ids, alvos)
            ]

    raise ValueError("Não foi possível sortear sem repetir. Tente novamente.")


DRAW_STRATEGIES = {
    "sorteio": sortear_vencedores,
    "pareamento": sortear_pareamento,
}


# ---------------------------------------------------------------------------
# Autocomplete
# ---------------------------------------------------------------------------

async def autocompletar_evento(interaction: discord.Interaction, current: str):
    supabase = getattr(interaction.client, "supabase", None)
    if not interaction.guild_id or supabase is None:
        return []
    try:
        res = (
            supabase.table("events")
            .select("id,name,status")
            .eq("guild_id", interaction.guild_id)
            .order("created_at", desc=True)
            .limit(25)
            .execute()
        )
    except Exception:
        return []

    busca = (current or "").lower()
    escolhas = []
    for evento in res.data or []:
        rotulo = f"{evento['name']} [{id_curto(evento)}]"
        if busca and busca not in rotulo.lower() and not str(evento["id"]).startswith(busca):
            continue
        escolhas.append(app_commands.Choice(name=rotulo[:100], value=str(evento["id"])))
    return escolhas[:25]


# ---------------------------------------------------------------------------
# Botões persistentes
# ---------------------------------------------------------------------------

class EntrarButton(discord.ui.Button):
    def __init__(self, cog, event_id: str):
        super().__init__(
            label="Participar",
            emoji="🎟️",
            style=discord.ButtonStyle.success,
            custom_id=f"evento:entrar:{event_id}",
        )
        self.cog = cog
        self.event_id = event_id

    async def callback(self, interaction: discord.Interaction):
        await self.cog.entrar(interaction, self.event_id)


class SairButton(discord.ui.Button):
    def __init__(self, cog, event_id: str):
        super().__init__(
            label="Sair",
            emoji="🚪",
            style=discord.ButtonStyle.secondary,
            custom_id=f"evento:sair:{event_id}",
        )
        self.cog = cog
        self.event_id = event_id

    async def callback(self, interaction: discord.Interaction):
        await self.cog.sair(interaction, self.event_id)


class EventView(discord.ui.View):
    """View persistente de um evento (custom_id carrega o ID do evento)."""

    def __init__(self, cog, event_id: str, desativada: bool = False):
        super().__init__(timeout=None)
        entrar = EntrarButton(cog, event_id)
        sair = SairButton(cog, event_id)
        if desativada:
            entrar.disabled = True
            sair.disabled = True
        self.add_item(entrar)
        self.add_item(sair)


# ---------------------------------------------------------------------------
# Guia /evento help
# ---------------------------------------------------------------------------

TOPICOS_AJUDA = [
    ("geral", "Visão geral"),
    ("tipos", "Tipos de evento"),
    ("criar", "Criar e editar"),
    ("participar", "Como participar"),
    ("resultados", "Sorteio e resultados"),
    ("admin", "Administração"),
    ("exemplos", "Receitas prontas"),
]


def _pagina_ajuda(chave, label, titulo, descricao, campos, rodape):
    embed = discord.Embed(title=titulo, description=descricao, color=0x5865F2)
    for nome, valor, inline in campos:
        embed.add_field(name=nome, value=valor, inline=inline)
    embed.set_footer(text=rodape)
    return (chave, label, embed)


def montar_paginas_ajuda():
    """Páginas do /evento help. Cada embed fica dentro dos limites do Discord."""
    return [
        _pagina_ajuda(
            "geral", "Visão geral",
            "🎉 Eventos — como funciona",
            (
                "Sistema genérico de **inscrição por botão + sorteio**.\n"
                "Serve para amigo oculto, rifa/giveaway, duplas e qualquer dinâmica parecida — "
                "nada fica preso ao Natal nem a um tipo só de evento."
            ),
            [
                ("1️⃣ Criar", (
                    "`/evento criar` publica um anúncio com os botões **Participar** e **Sair**.\n"
                    "Você escolhe tipo, nome, descrição, prazo, prêmio e imagem."
                ), False),
                ("2️⃣ Inscrever", (
                    "Qualquer pessoa do servidor clica em **Participar** "
                    "(visitante, membro, aliado, staff...).\n"
                    "O anúncio mostra a contagem de inscritos e, se houver restrição, "
                    "apenas os cargos permitidos podem entrar.\n"
                    "Use `/evento editar` para ajustar os cargos permitidos."
                ), False),
                ("3️⃣ Encerrar/sortear", (
                    "Com prazo definido, o bot **fecha e sorteia sozinho** (verifica a cada 30 s).\n"
                    "Sem prazo (ou antes dele), o admin usa `/evento encerrar` e `/evento sortear`."
                ), False),
                ("4️⃣ Resultado", (
                    "**Sorteio:** vencedores anunciados no canal + DM para cada um.\n"
                    "**Pareamento:** cada um recebe quem tirou **somente por DM** (nunca em público).\n"
                    "Todos podem reconferir com `/evento resultado`."
                ), False),
                ("💾 Dados", (
                    "Tudo fica no Supabase (`events`, `event_participants`, `event_results`), "
                    "sobrevive a reinícios e pode ser consultado depois."
                ), False),
                ("🔑 Permissões", (
                    "Criar/gerenciar: **Gerenciar Mensagens**.\n"
                    "Participar, ver info e ver o próprio resultado: qualquer pessoa."
                ), False),
                ("🆔 ID do evento", (
                    "O rodapé do anúncio mostra um ID curto (ex.: `a1b2c3d4`).\n"
                    "Nos comandos você pode usar esse ID, o UUID completo ou o nome exato."
                ), False),
            ],
            "Use o menu ou as setas para navegar",
        ),

        _pagina_ajuda(
            "tipos", "Tipos de evento",
            "🎯 Tipos de evento",
            "O tipo define o que acontece no sorteio e como o resultado é entregue.",
            [
                ("🎟️ Sorteio", (
                    "Escolhe **N vencedores** entre os inscritos.\n"
                    "• `vencedores`: 1 a 50\n"
                    "• `premio`: texto livre (opcional)\n"
                    "• Resultado: anúncio público + DM para cada vencedor\n"
                    "• Ideal para: rifa, giveaway, sorteio de prêmio, escolha de equipe."
                ), False),
                ("🎁 Pareamento", (
                    "Cada inscrito recebe **outro inscrito em segredo**.\n"
                    "• Ninguém tira a si mesmo\n"
                    "• Todos são sorteados exatamente uma vez\n"
                    "• Resultado só por DM / `/evento resultado`\n"
                    "• Ideal para: amigo oculto, troca de presentes, duplas."
                ), False),
                ("🔁 Modo recíproco", (
                    "`reciproco:true` forma pares mútuos **A ↔ B** e precisa de número **par** de inscritos.\n"
                    "Use quando as duas pessoas da dupla precisam se presentear."
                ), False),
                ("⚖️ Regras do sorteio", (
                    "• Sorteio: mínimo 1 inscrito\n"
                    "• Pareamento: mínimo 2\n"
                    "• Recíproco: mínimo 2 e quantidade par\n"
                    "• Sem inscritos suficientes, o evento é encerrado sem sorteio e o canal é avisado."
                ), False),
            ],
            "Dica: o tipo define como o resultado é entregue",
        ),

        _pagina_ajuda(
            "criar", "Criar e editar",
            "🛠️ Criar e editar eventos",
            "Todos os comandos aceitam o ID curto, o UUID completo ou o nome exato do evento.",
            [
                ("`/evento criar` — obrigatórios", (
                    "`tipo` — **Sorteio** ou **Pareamento**\n"
                    "`nome` — título do anúncio (até 100 caracteres)"
                ), False),
                ("`/evento criar` — opcionais", (
                    "`descricao` — texto do anúncio (há um padrão por tipo)\n"
                    "`canal` — onde publicar (padrão: canal atual)\n"
                    "`duracao` — prazo (vazio = encerramento manual)\n"
                    "`vencedores` — 1 a 50 (só sorteio)\n"
                    "`premio` — prêmio (só sorteio)\n"
                    "`reciproco` — pares A↔B (só pareamento)\n"
                    "`imagem` — URL de imagem para o anúncio\n"
                    "`cargos` — cargos que podem entrar (separados por espaço, ex.: `@Membro @VIP`). Se vazio, qualquer um pode entrar."
                ), False),
                ("⏰ Formatos de prazo", (
                    "`5d` / `5 dias` · `12h` · `30m` · `1h30m`\n"
                    "`20/12` · `20/12 18:00` · `20/12/2026 18:00` · `2026-12-20 18:00`\n"
                    "Sem `duracao` = manual.\n"
                    "Datas sem ano usam o ano atual (se já passou, o próximo). Fuso: Brasília (UTC-3)."
                ), False),
                ("✏️ `/evento editar`", (
                    "Edita `nome`, `descricao`, `duracao`, `premio`, `imagem` e `cargos` a qualquer momento.\n"
                    "Use `-` para limpar descrição/prêmio/imagem ou remover a restrição de cargos.\n"
                    "Use `duracao:manual` para remover o prazo.\n"
                    "O anúncio é atualizado na hora."
                ), False),
                ("🧪 Exemplos", (
                    "`/evento criar tipo:Sorteio nome:\"Rifa\" premio:\"10 mil gemas\" vencedores:3 duracao:\"20/12 18:00\"`\n"
                    "`/evento criar tipo:Pareamento nome:\"Amigo Oculto\" duracao:\"5d\"`\n"
                    "`/evento criar tipo:Pareamento nome:\"Duplas\" reciproco:true duracao:\"12h\"`"
                ), False),
            ],
            "Dica: dá para editar tudo depois de criar",
        ),

        _pagina_ajuda(
            "participar", "Como participar",
            "🙋 Como participar",
            "A inscrição é feita pelos botões do próprio anúncio, sem comando.",
            [
                ("Os botões", (
                    "**🎟️ Participar** — entra no evento e recebe confirmação privada com sua posição.\n"
                    "**🚪 Sair** — cancela a inscrição enquanto as inscrições estiverem abertas."
                ), False),
                ("Quem pode", (
                    "Qualquer pessoa que veja o anúncio: visitante, membro, aliado, staff.\n"
                    "Cargos permitidos (configurados ao criar/editar): apenas usuários com esses cargos podem participar.\n"
                    "Sem restrição: qualquer pessoa pode entrar."
                ), False),
                ("Anti-duplicidade", (
                    "Clicar de novo em **Participar** não cria inscrição repetida — o bot avisa que você já "
                    "está dentro e mostra sua posição."
                ), False),
                ("Contador", (
                    "O anúncio atualiza sozinho com o total de inscritos.\n"
                    "As atualizações são agrupadas para não tomar rate limit em enxurrada de cliques."
                ), False),
                ("Quando fecha", (
                    "No prazo ou quando o admin encerra, os botões são desativados e o bot responde "
                    "“inscrições encerradas”. Depois disso ninguém entra nem sai."
                ), False),
                ("Privacidade", (
                    "No pareamento, ninguém vê quem tirou quem: nem o canal, nem os outros participantes.\n"
                    "Só você, na sua DM ou em `/evento resultado`."
                ), False),
            ],
            "Inscrição só por botão, sem comando",
        ),

        _pagina_ajuda(
            "resultados", "Sorteio e resultados",
            "🎲 Encerrar, sortear e consultar",
            "O sorteio pode ser automático (pelo prazo) ou manual (pelo admin).",
            [
                ("Automático", (
                    "Com `duracao` definida, o bot fecha e sorteia sozinho quando o prazo chega "
                    "(verifica a cada 30 segundos). Ninguém precisa estar online."
                ), False),
                ("Manual", (
                    "`/evento encerrar` — apenas fecha as inscrições.\n"
                    "`/evento sortear` — fecha se ainda estiver aberto e realiza o sorteio.\n"
                    "`refazer:true` — apaga o resultado anterior e sorteia de novo."
                ), False),
                ("Entrega do resultado", (
                    "**Sorteio:** anúncio público com os vencedores + DM para cada um.\n"
                    "**Pareamento:** DM individual com o nome de quem tirou.\n"
                    "Se a DM estiver fechada, o bot avisa no canal e a pessoa usa `/evento resultado`."
                ), False),
                ("`/evento resultado`", (
                    "Mostra **apenas para você** o seu resultado.\n"
                    "Funciona a qualquer momento depois do sorteio, mesmo que a DM tenha falhado.\n"
                    "No sorteio, também informa se você não foi sorteado."
                ), False),
                ("`/evento resultados`", (
                    "Admin: lista todos os vencedores ou todos os pares.\n"
                    "É ephemeral (só quem usou vê) — no pareamento, confidencial."
                ), False),
                ("⚠️ Importante", (
                    "Pareamento nunca é anunciado em público.\n"
                    "O resultado fica salvo no banco: reiniciar o bot não perde nada."
                ), False),
            ],
            "Resultados ficam salvos no Supabase",
        ),

        _pagina_ajuda(
            "admin", "Administração",
            "🛡️ Administração e manutenção",
            "Comandos de admin exigem **Gerenciar Mensagens** (o Discord os esconde de quem não tem).",
            [
                ("Status do evento", (
                    "🟢 `aberto` — inscrições rolando\n"
                    "🟡 `encerrado` — fechado, aguardando sorteio\n"
                    "🔵 `sorteado` — resultado pronto\n"
                    "🔴 `cancelado` — encerrado sem uso"
                ), False),
                ("`/evento info`", (
                    "Qualquer pessoa: detalhes, prazo, contagem e se **você** está inscrito."
                ), False),
                ("`/evento participantes`", (
                    "Admin: lista todos os inscritos com posição e data de entrada "
                    "(ephemeral, em páginas de 20)."
                ), False),
                ("`/evento listar`", (
                    "Lista os últimos 20 eventos do servidor com status, tipo e nº de inscritos."
                ), False),
                ("`/evento cancelar`", (
                    "Admin: muda para `cancelado` e desativa os botões.\n"
                    "Exige `confirmar:true`.\n"
                    "As inscrições e resultados continuam no banco (histórico)."
                ), False),
                ("`/evento excluir`", (
                    "Admin: apaga o anúncio, as inscrições e os resultados (cascata).\n"
                    "Exige `confirmar:true`. Não tem volta."
                ), False),
                ("🔁 Reaproveitar", (
                    "Um evento é descartável: pode excluir depois do uso sem afetar o resto do bot.\n"
                    "Para outra dinâmica, é só criar um evento novo — o sistema não é exclusivo de amigo oculto."
                ), False),
            ],
            "Comandos de admin exigem Gerenciar Mensagens",
        ),

        _pagina_ajuda(
            "exemplos", "Receitas prontas",
            "🧩 Receitas prontas",
            "Copie, cole e ajuste os nomes/prazos conforme a sua comunidade.",
            [
                ("🎄 Amigo oculto de 5 dias", (
                    "`/evento criar tipo:Pareamento nome:\"Amigo Oculto\" descricao:\"Entre até domingo!\" duracao:\"5d\"`\n"
                    "No prazo, cada um recebe o nome por DM. Quem não recebeu usa `/evento resultado`."
                ), False),
                ("🎁 Rifa com prêmio", (
                    "`/evento criar tipo:Sorteio nome:\"Rifa\" premio:\"10 mil gemas\" vencedores:1 duracao:\"20/12 18:00\"`"
                ), False),
                ("👥 Duplas recíprocas", (
                    "`/evento criar tipo:Pareamento nome:\"Duplas\" reciproco:true duracao:\"12h\"`\n"
                    "Precisa de número par de inscritos."
                ), False),
                ("📢 Sorteio manual", (
                    "`/evento criar tipo:Sorteio nome:\"Sorteio da live\"`\n"
                    "Sem prazo. Depois: `/evento encerrar` e `/evento sortear`."
                ), False),
                ("✏️ Corrigir depois", (
                    "`/evento editar nome:\"Novo nome\" descricao:\"-\" premio:\"100 gemas\"`\n"
                    "`descricao:-` limpa a descrição; `duracao:manual` remove o prazo."
                ), False),
                ("🔁 Sortear de novo", (
                    "`/evento sortear refazer:true` — apaga o resultado anterior e sorteia outra vez "
                    "(útil se alguém saiu do servidor)."
                ), False),
            ],
            "Copie, cole e ajuste os nomes e prazos",
        ),
    ]


class SeletorAjuda(discord.ui.Select):
    def __init__(self, view, opcoes):
        super().__init__(
            placeholder="Ir para uma seção...",
            min_values=1,
            max_values=1,
            options=opcoes,
        )
        self.view_pai = view

    async def callback(self, interaction: discord.Interaction):
        await self.view_pai.ir_para(interaction, int(self.values[0]))


class AjudaEventosView(discord.ui.View):
    """Paginação do /evento help (menu + setas, só para quem abriu)."""

    def __init__(self, paginas, autor_id: int, indice: int = 0):
        super().__init__(timeout=180)
        self.paginas = paginas
        self.autor_id = autor_id
        self.indice = indice
        self.rodapes = [embed.footer.text or "" for _, _, embed in paginas]
        self.seletor = SeletorAjuda(self, self._opcoes())
        self.add_item(self.seletor)
        self.sincronizar()

    def _opcoes(self):
        return [
            discord.SelectOption(label=label, value=str(i), default=(i == self.indice))
            for i, (_, label, _) in enumerate(self.paginas)
        ]

    def sincronizar(self):
        self.seletor.options = self._opcoes()
        self.anterior.disabled = self.indice <= 0
        self.proximo.disabled = self.indice >= len(self.paginas) - 1
        total = len(self.paginas)
        for i, (_, _, embed) in enumerate(self.paginas):
            embed.set_footer(text=f"{self.rodapes[i]} • Página {i + 1}/{total}")

    def embed_atual(self):
        return self.paginas[self.indice][2]

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await interaction.response.send_message(
                "❌ Só quem abriu este guia pode navegar por ele.", ephemeral=True
            )
            return False
        return True

    async def ir_para(self, interaction: discord.Interaction, indice: int):
        self.indice = max(0, min(indice, len(self.paginas) - 1))
        self.sincronizar()
        await interaction.response.edit_message(embed=self.embed_atual(), view=self)

    @discord.ui.button(label="◀ Anterior", style=discord.ButtonStyle.secondary)
    async def anterior(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.ir_para(interaction, self.indice - 1)

    @discord.ui.button(label="Próxima ▶", style=discord.ButtonStyle.primary)
    async def proximo(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.ir_para(interaction, self.indice + 1)


# ---------------------------------------------------------------------------
# Cog
# ---------------------------------------------------------------------------

class Eventos(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Evita que o loop automático processe o mesmo evento duas vezes.
        self._processando = set()
        # Agrupa várias inscrições seguidas em uma única edição do anúncio.
        self._refresh_pendentes = {}
        self._avisou_tabela = False

    # ---------- ciclo de vida ----------

    async def cog_load(self):
        if not self.verificar_agendador.is_running():
            self.verificar_agendador.start()
        await self.reidratar_views()

    async def cog_unload(self):
        self.verificar_agendador.cancel()
        for tarefa in self._refresh_pendentes.values():
            tarefa.cancel()
        self._refresh_pendentes.clear()

    async def reidratar_views(self):
        """Registra as views persistentes dos eventos que ainda aceitam inscrição."""
        try:
            res = (
                self.bot.supabase.table("events")
                .select("id")
                .eq("status", "aberto")
                .execute()
            )
            for evento in res.data or []:
                self.bot.add_view(EventView(self, str(evento["id"])))
            if res.data:
                print(f"🎉 [EVENTOS] {len(res.data)} evento(s) aberto(s) reidratado(s).")
        except Exception as e:
            if "Could not find the table" in str(e):
                if not self._avisou_tabela:
                    print(
                        "⚠️ [EVENTOS] Tabelas de eventos não encontradas. "
                        "Rode o arquivo migracao_eventos.sql no SQL Editor do Supabase."
                    )
                    self._avisou_tabela = True
            else:
                print(f"⚠️ [EVENTOS] Não foi possível reidratar as views: {e}")

    # ---------- acesso ao banco ----------

    def buscar_evento(self, event_id: str):
        res = (
            self.bot.supabase.table("events")
            .select("*")
            .eq("id", event_id)
            .maybe_single()
            .execute()
        )
        return res.data

    def resolver_evento(self, guild_id: int, texto: str) -> dict:
        """Aceita UUID completo, prefixo de ID ou nome exato."""
        texto = (texto or "").strip()
        if not texto:
            raise LookupError("Informe o evento (ID ou nome).")

        if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", texto):
            res = (
                self.bot.supabase.table("events")
                .select("*")
                .eq("id", texto)
                .eq("guild_id", guild_id)
                .maybe_single()
                .execute()
            )
            if res.data:
                return res.data
            raise LookupError("Evento não encontrado neste servidor.")

        res = (
            self.bot.supabase.table("events")
            .select("*")
            .eq("guild_id", guild_id)
            .order("created_at", desc=True)
            .limit(300)
            .execute()
        )
        eventos = res.data or []
        candidatos = [
            e for e in eventos
            if str(e["id"]).lower().startswith(texto.lower())
            or str(e["name"]).strip().lower() == texto.lower()
        ]

        if len(candidatos) == 1:
            return candidatos[0]
        if not candidatos:
            raise LookupError("Evento não encontrado. Use o ID ou o nome exato.")
        raise LookupError("Mais de um evento corresponde. Use o ID do evento.")

    def participantes(self, event_id: str) -> list:
        res = (
            self.bot.supabase.table("event_participants")
            .select("user_id,username,joined_at")
            .eq("event_id", event_id)
            .order("joined_at")
            .execute()
        )
        return res.data or []

    def resultados(self, event_id: str) -> list:
        res = (
            self.bot.supabase.table("event_results")
            .select("*")
            .eq("event_id", event_id)
            .order("position")
            .execute()
        )
        return res.data or []

    def claim(self, event_id: str, de: str, para: str, extra: dict | None = None) -> bool:
        """Transição de status atômica: só um processo consegue mudar."""
        payload = {"status": para}
        if extra:
            payload.update(extra)
        res = (
            self.bot.supabase.table("events")
            .update(payload)
            .eq("id", event_id)
            .eq("status", de)
            .execute()
        )
        return bool(res.data)

    # ---------- interface ----------

    def montar_embed(self, evento: dict, total: int, extra: tuple | None = None) -> discord.Embed:
        tipo = TIPOS.get(evento["type"], {"emoji": "🎉", "nome": str(evento["type"]).title(), "descricao_padrao": ""})
        emoji_status, rotulo_status, cor = STATUS_INFO.get(
            evento["status"], ("⚪", evento["status"], 0x95A5A6)
        )
        config = evento.get("config") or {}

        embed = discord.Embed(
            title=f"{tipo['emoji']} {evento['name']}",
            description=evento.get("description") or tipo.get("descricao_padrao", ""),
            color=cor,
        )
        if evento.get("image_url"):
            embed.set_image(url=evento["image_url"])

        embed.add_field(name="📌 Tipo", value=tipo["nome"], inline=True)
        embed.add_field(name="👥 Inscritos", value=f"**{total}**", inline=True)
        embed.add_field(name="📣 Status", value=f"{emoji_status} {rotulo_status}", inline=True)

        fecha = parse_dt(evento.get("closes_at"))
        if fecha:
            embed.add_field(
                name="⏰ Encerra",
                value=f"{ts(fecha, 'f')}\n({ts(fecha, 'R')})",
                inline=True,
            )
        else:
            embed.add_field(name="⏰ Encerra", value="Manual (admin)", inline=True)

        if evento["type"] == "sorteio":
            embed.add_field(name="🏆 Vencedores", value=f"`{config.get('vencedores', 1)}`", inline=True)
            if config.get("premio"):
                embed.add_field(name="🎁 Prêmio", value=str(config["premio"])[:200], inline=True)
        elif evento["type"] == "pareamento":
            modo = (
                "Pares recíprocos (A ↔ B)"
                if config.get("reciproco")
                else "Cada um tira alguém diferente de si"
            )
            embed.add_field(name="🔀 Modo", value=modo, inline=True)

        # Mostrar restrição de cargos se houver
        cargos_permitidos = config.get("cargos")
        if cargos_permitidos:
            mentions = " ".join(f"<@&{role_id}>" for role_id in cargos_permitidos)
            embed.add_field(name="🎫 Quem pode entrar", value=mentions or "Aberto a todos", inline=False)

        if extra:
            embed.add_field(name=extra[0], value=extra[1], inline=False)

        criador = evento.get("created_by")
        rodape = f"ID: {id_curto(evento)}"
        if criador:
            rodape += f" • por <@{criador}>"
        rodape += " • /evento resultado"
        embed.set_footer(text=rodape)
        return embed

    def montar_view(self, event_id: str, desativada: bool = False) -> EventView:
        return EventView(self, event_id, desativada=desativada)

    def pegar_canal(self, evento: dict):
        return self.bot.get_channel(int(evento["channel_id"]))

    async def refresh_anuncio(self, evento: dict):
        """Atualiza o embed do anúncio (contador, status e botões)."""
        pendente = self._refresh_pendentes.pop(evento["id"], None)
        if pendente and not pendente.done():
            pendente.cancel()

        if not evento.get("message_id"):
            return
        canal = self.pegar_canal(evento)
        if canal is None:
            return
        try:
            mensagem = await canal.fetch_message(int(evento["message_id"]))
        except Exception:
            return

        total = len(self.participantes(evento["id"]))
        try:
            await mensagem.edit(
                embed=self.montar_embed(evento, total),
                view=self.montar_view(evento["id"], desativada=evento["status"] != "aberto"),
            )
        except Exception as e:
            print(f"⚠️ [EVENTOS] Falha ao atualizar anúncio {id_curto(evento)}: {e}")

    def agendar_refresh(self, evento: dict):
        """Atualiza o anúncio em segundo plano, juntando cliques em sequência."""
        eid = evento["id"]
        atual = self._refresh_pendentes.get(eid)
        if atual and not atual.done():
            return
        self._refresh_pendentes[eid] = asyncio.create_task(self._refresh_depois(eid, evento))

    async def _refresh_depois(self, eid: str, evento: dict):
        try:
            await asyncio.sleep(2)
        finally:
            self._refresh_pendentes.pop(eid, None)
        try:
            await self.refresh_anuncio(evento)
        except Exception as e:
            print(f"⚠️ [EVENTOS] Falha ao atualizar anúncio {id_curto(evento)}: {e}")

    async def enviar_dm(self, user_id, embed):
        alvo = self.bot.get_user(int(user_id))
        if alvo is None:
            alvo = await self.bot.fetch_user(int(user_id))
        await alvo.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    def canal_de(self, evento: dict):
        return self.bot.get_channel(int(evento["channel_id"]))

    # ---------- inscrição ----------

    async def entrar(self, interaction: discord.Interaction, event_id: str):
        evento = self.buscar_evento(event_id)
        if not evento:
            return await interaction.response.send_message(
                "❌ Este evento não existe mais.", ephemeral=True
            )

        if evento["status"] != "aberto":
            return await interaction.response.send_message(
                f"🔒 As inscrições de **{evento['name']}** já foram encerradas.", ephemeral=True
            )

        fecha = parse_dt(evento.get("closes_at"))
        if fecha and fecha <= agora():
            return await interaction.response.send_message(
                "⏰ O prazo de inscrição terminou. Aguarde o resultado do sorteio.", ephemeral=True
            )

        # Verificar restrição de cargos
        cargos_permitidos = evento.get("config", {}).get("cargos")
        if cargos_permitidos:
            # Em guild context, interaction.user é um Member com .roles
            user_roles = {r.id for r in getattr(interaction.user, "roles", [])}
            if not any(role_id in user_roles for role_id in cargos_permitidos):
                return await interaction.response.send_message(
                    "🔒 Você não possui o cargo necessário para participar deste evento.", ephemeral=True
                )

        inscritos = self.participantes(event_id)
        if any(str(p["user_id"]) == str(interaction.user.id) for p in inscritos):
            posicao = next(
                (i + 1 for i, p in enumerate(inscritos) if str(p["user_id"]) == str(interaction.user.id)),
                None,
            )
            texto = "❌ Você já está inscrito"
            if posicao:
                texto += f" (posição **{posicao}**)"
            texto += ". Clique em **Sair** se quiser cancelar."
            return await interaction.response.send_message(texto, ephemeral=True)

        try:
            self.bot.supabase.table("event_participants").insert({
                "event_id": event_id,
                "user_id": str(interaction.user.id),
                "username": interaction.user.display_name,
            }).execute()
        except Exception as e:
            print(f"⚠️ [EVENTOS] Erro ao inscrever em {id_curto(evento)}: {e}")
            return await interaction.response.send_message(
                "❌ Não consegui registrar sua inscrição. Tente novamente.", ephemeral=True
            )

        posicao = len(inscritos) + 1
        await interaction.response.send_message(
            f"✅ Inscrição confirmada!\nVocê é o **{posicao}º** participante de **{evento['name']}**.",
            ephemeral=True,
        )
        self.agendar_refresh(evento)

    async def sair(self, interaction: discord.Interaction, event_id: str):
        evento = self.buscar_evento(event_id)
        if not evento:
            return await interaction.response.send_message(
                "❌ Este evento não existe mais.", ephemeral=True
            )

        if evento["status"] != "aberto":
            return await interaction.response.send_message(
                "🔒 As inscrições já foram encerradas; não é mais possível sair.", ephemeral=True
            )

        try:
            res = (
                self.bot.supabase.table("event_participants")
                .delete()
                .eq("event_id", event_id)
                .eq("user_id", str(interaction.user.id))
                .execute()
            )
        except Exception as e:
            print(f"⚠️ [EVENTOS] Erro ao remover inscrição: {e}")
            return await interaction.response.send_message(
                "❌ Não consegui cancelar sua inscrição. Tente novamente.", ephemeral=True
            )

        if res.data:
            await interaction.response.send_message(
                f"🚪 Sua inscrição em **{evento['name']}** foi cancelada.", ephemeral=True
            )
            self.agendar_refresh(evento)
        else:
            await interaction.response.send_message(
                "❌ Você não está inscrito neste evento.", ephemeral=True
            )

    # ---------- sorteio ----------

    def sortear(self, evento: dict, participantes: list) -> list:
        estrategia = DRAW_STRATEGIES.get(evento["type"])
        if estrategia is None:
            raise ValueError(f"Tipo de evento sem estratégia de sorteio: `{evento['type']}`.")

        minimo = MINIMO_PARTICIPANTES.get(evento["type"], 1)
        if len(participantes) < minimo:
            raise ValueError(
                f"Este evento precisa de pelo menos **{minimo}** participante(s) "
                f"e há apenas **{len(participantes)}**."
            )

        resultados = estrategia(evento, participantes)
        self.bot.supabase.table("event_results").delete().eq("event_id", evento["id"]).execute()
        self.bot.supabase.table("event_results").insert(resultados).execute()
        return resultados

    async def notificar(self, evento: dict, resultados: list) -> list:
        """Entrega os resultados (DM no pareamento, DM + anúncio no sorteio)."""
        canal = self.canal_de(evento)
        tipo = evento["type"]
        config = evento.get("config") or {}
        falhas = []
        entregues = []

        if tipo == "pareamento":
            for resultado in resultados:
                alvo_id = resultado["target_id"]
                membro = None
                if self.bot.get_guild(int(evento["guild_id"])):
                    membro = self.bot.get_guild(int(evento["guild_id"])).get_member(int(alvo_id))
                alvo_txt = f"<@{alvo_id}>" if membro else f"<@{alvo_id}> (`{alvo_id}`)"
                embed = discord.Embed(
                    title=f"🎁 {evento['name']}",
                    description=(
                        "O sorteio foi realizado!\n\n"
                        f"**Você tirou:**\n# {alvo_txt}\n\n"
                        "*Essa informação é secreta — não conte para ninguém.*"
                    ),
                    color=0x2ECC71,
                )
                embed.set_footer(text=f"Evento: {evento['name']} • ID {id_curto(evento)}")
                try:
                    await self.enviar_dm(resultado["user_id"], embed)
                    entregues.append(resultado["user_id"])
                except Exception:
                    falhas.append(resultado["user_id"])

            if entregues:
                self.bot.supabase.table("event_results").update({"delivered": True}).eq(
                    "event_id", evento["id"]
                ).in_("user_id", entregues).execute()

            if canal:
                descricao = (
                    "Cada participante recebeu o nome de quem tirou por **mensagem privada**.\n"
                    f"Não recebeu? Use `/evento resultado` e escolha **{evento['name']}**."
                )
                if falhas:
                    mencoes = ", ".join(f"<@{uid}>" for uid in falhas)
                    descricao += f"\n\n⚠️ Não consegui enviar DM para: {mencoes}"
                await canal.send(
                    embed=discord.Embed(
                        title=f"🎉 {evento['name']} — sorteio realizado!",
                        description=descricao,
                        color=0x2ECC71,
                    )
                )
        else:
            vencedores = sorted(resultados, key=lambda r: r.get("position") or 0)
            premio = config.get("premio")
            linhas = [f"**{r['position']}º** — <@{r['user_id']}>" for r in vencedores]
            embed_publico = discord.Embed(
                title=f"🏆 Resultado — {evento['name']}",
                description="\n".join(linhas),
                color=0x2ECC71,
            )
            if premio:
                embed_publico.add_field(name="🎁 Prêmio", value=str(premio)[:200], inline=False)

            if canal:
                await canal.send(embed=embed_publico, allowed_mentions=discord.AllowedMentions(users=True))

            for resultado in vencedores:
                dm = discord.Embed(
                    title=f"🏆 Você ganhou — {evento['name']}!",
                    description=(
                        f"Parabéns, você ficou em **{resultado['position']}º lugar**!"
                        + (f"\n\n**Prêmio:** {premio}" if premio else "")
                    ),
                    color=0xF1C40F,
                )
                try:
                    await self.enviar_dm(resultado["user_id"], dm)
                    entregues.append(resultado["user_id"])
                except Exception:
                    falhas.append(resultado["user_id"])

            if entregues:
                self.bot.supabase.table("event_results").update({"delivered": True}).eq(
                    "event_id", evento["id"]
                ).in_("user_id", entregues).execute()

        return falhas

    async def realizar_sorteio(self, evento: dict, participantes: list) -> list:
        resultados = self.sortear(evento, participantes)
        agora_iso = agora().isoformat()
        self.bot.supabase.table("events").update({
            "status": "sorteado",
            "drawn_at": agora_iso,
        }).eq("id", evento["id"]).execute()
        evento.update({"status": "sorteado", "drawn_at": agora_iso})
        await self.refresh_anuncio(evento)
        try:
            await self.notificar(evento, resultados)
        except Exception as e:
            print(f"⚠️ [EVENTOS] Sorteio {id_curto(evento)} salvo, mas falhou ao notificar: {e}")
        return resultados

    # ---------- agendador ----------

    @tasks.loop(seconds=30)
    async def verificar_agendador(self):
        try:
            pendentes = (
                self.bot.supabase.table("events")
                .select("*")
                .eq("status", "aberto")
                .lte("closes_at", agora().isoformat())
                .execute()
            ).data or []
        except Exception as e:
            if "Could not find the table" in str(e):
                if not self._avisou_tabela:
                    print(
                        "⚠️ [EVENTOS] Tabelas de eventos não encontradas. "
                        "Rode o arquivo migracao_eventos.sql no SQL Editor do Supabase."
                    )
                    self._avisou_tabela = True
            else:
                print(f"⚠️ [EVENTOS] Falha ao consultar eventos agendados: {e}")
            return

        for evento in pendentes:
            if evento["id"] in self._processando:
                continue
            if not self.claim(
                evento["id"], "aberto", "sorteado",
                {"drawn_at": agora().isoformat()},
            ):
                continue

            self._processando.add(evento["id"])
            try:
                participantes = self.participantes(evento["id"])
                try:
                    resultados = self.sortear(evento, participantes)
                except ValueError as erro:
                    self.bot.supabase.table("events").update({
                        "status": "encerrado",
                        "drawn_at": None,
                    }).eq("id", evento["id"]).execute()
                    evento.update({"status": "encerrado", "drawn_at": None})
                    await self.refresh_anuncio(evento)
                    canal = self.canal_de(evento)
                    if canal:
                        await canal.send(embed=discord.Embed(
                            title=f"⚠️ {evento['name']} encerrado sem sorteio",
                            description=str(erro),
                            color=0xE74C3C,
                        ))
                    continue

                evento.update({"status": "sorteado"})
                await self.refresh_anuncio(evento)
            except Exception as e:
                print(f"⚠️ [EVENTOS] Falha no sorteio automático {id_curto(evento)}: {e}")
                self.bot.supabase.table("events").update({"status": "encerrado"}).eq(
                    "id", evento["id"]
                ).execute()
                continue
            finally:
                self._processando.discard(evento["id"])

            try:
                await self.notificar(evento, resultados)
            except Exception as e:
                print(
                    f"⚠️ [EVENTOS] Sorteio {id_curto(evento)} salvo, "
                    f"mas falhou ao notificar: {e}"
                )

    @verificar_agendador.before_loop
    async def antes_do_agendador(self):
        await self.bot.wait_until_ready()

    # ---------- comandos ----------

    evento = app_commands.Group(
        name="evento",
        description="Sorteios e pareamentos (amigo oculto, giveaway, duplas...)",
        guild_only=True,
    )

    @evento.command(name="criar", description="Cria um evento com botão de inscrição")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(
        tipo="Como o resultado será formado",
        nome="Título do evento",
        descricao="Texto do anúncio (opcional)",
        canal="Onde publicar o anúncio (padrão: canal atual)",
        duracao="Prazo: 5d, 12h, 30m ou 20/12 18:00. Vazio = encerramento manual",
        vencedores="Quantidade de vencedores (só sorteio)",
        premio="Prêmio do sorteio (opcional)",
        reciproco="Pareamento em pares mútuos A↔B (só pareamento)",
        imagem="URL de imagem para o anúncio (opcional)",
        cargos="Cargos que podem entrar no evento (separados por espaço). Deixe vazio para permitir qualquer um.",
    )
    @app_commands.choices(tipo=[
        app_commands.Choice(name="Sorteio — escolhe vencedores", value="sorteio"),
        app_commands.Choice(name="Pareamento — amigo oculto / duplas", value="pareamento"),
    ])
    async def evento_criar(
        self,
        interaction: discord.Interaction,
        tipo: str,
        nome: str,
        descricao: str = None,
        canal: discord.TextChannel = None,
        duracao: str = None,
        vencedores: app_commands.Range[int, 1, MAX_VENCEDORES] = 1,
        premio: str = None,
        reciproco: bool = False,
        imagem: str = None,
        cargos: str = None,
    ):
        if tipo not in TIPOS:
            return await interaction.response.send_message("❌ Tipo de evento inválido.", ephemeral=True)

        nome = nome.strip()
        if not nome:
            return await interaction.response.send_message("❌ O evento precisa de um nome.", ephemeral=True)

        if imagem and not imagem.lower().startswith(("http://", "https://")):
            return await interaction.response.send_message(
                "❌ A imagem precisa ser uma URL começando com http(s)://", ephemeral=True
            )

        closes_at = None
        if duracao:
            try:
                closes_at = parse_quando(duracao)
            except ValueError as erro:
                return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        config = {}
        if tipo == "sorteio":
            config["vencedores"] = int(vencedores)
            if premio:
                config["premio"] = premio.strip()[:200]
        if tipo == "pareamento":
            config["reciproco"] = bool(reciproco)

        # Processar cargos permitidos
        config["cargos"] = []
        if cargos:
            # Parsear menções de cargo: @Nome ou <@&id>
            import re
            matches = re.findall(r'<@&(\d+)>|@(\S+)', cargos)
            role_ids = set()
            for id_str, nome in matches:
                if id_str:  # id_str é o ID numérico
                    try:
                        role_id = int(id_str)
                        role = interaction.guild.get_role(role_id)
                        if role:
                            role_ids.add(role_id)
                    except ValueError:
                        pass
                elif nome:  # nome é o nome do cargo
                    for role in interaction.guild.roles:
                        if role.name == nome and not role.is_default():
                            role_ids.add(role.id)

            if role_ids:
                config["cargos"] = list(role_ids)

        descricao = (descricao or "").strip() or TIPOS[tipo]["descricao_padrao"]
        if len(descricao) > 3500:
            return await interaction.response.send_message(
                "❌ A descrição é muito longa (máximo 3500 caracteres).", ephemeral=True
            )

        alvo = canal or interaction.channel
        if alvo is None:
            return await interaction.response.send_message(
                "❌ Não encontrei o canal para publicar o anúncio.", ephemeral=True
            )

        await interaction.response.defer(ephemeral=True, thinking=True)

        try:
            res = self.bot.supabase.table("events").insert({
                "guild_id": interaction.guild_id,
                "channel_id": alvo.id,
                "name": nome[:100],
                "description": descricao,
                "type": tipo,
                "status": "aberto",
                "closes_at": closes_at.isoformat() if closes_at else None,
                "created_by": str(interaction.user.id),
                "image_url": imagem or None,
                "config": config,
            }).execute()
            evento = res.data[0]
        except Exception as e:
            print(f"⚠️ [EVENTOS] Erro ao criar evento: {e}")
            return await interaction.followup.send(
                f"❌ Não consegui salvar o evento no banco: `{e}`", ephemeral=True
            )

        view = self.montar_view(evento["id"])
        try:
            mensagem = await alvo.send(embed=self.montar_embed(evento, 0), view=view)
        except Exception as e:
            self.bot.supabase.table("events").delete().eq("id", evento["id"]).execute()
            return await interaction.followup.send(
                f"❌ Não consegui publicar o anúncio em {alvo.mention}: `{e}`", ephemeral=True
            )

        self.bot.add_view(view)
        self.bot.supabase.table("events").update({"message_id": mensagem.id}).eq(
            "id", evento["id"]
        ).execute()

        prazo = f"Encerra {ts(closes_at, 'R')}." if closes_at else "Encerramento manual."
        await interaction.followup.send(
            f"✅ Evento **{evento['name']}** criado!\n"
            f"📣 Anúncio: {mensagem.jump_url}\n"
            f"🆔 ID: `{id_curto(evento)}` • {prazo}",
            ephemeral=True,
        )

    @evento.command(name="editar", description="Edita nome, descrição, prazo, prêmio ou imagem")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(
        evento="Evento (ID ou nome)",
        nome="Novo título",
        descricao="Nova descrição ('-' limpa)",
        duracao="Novo prazo: 5d, 12h, 20/12 18:00 ou 'manual'",
        premio="Novo prêmio ('-' limpa)",
        imagem="Nova imagem ('-' limpa)",
        cargos="Novos cargos permitidos (separados por espaço). '-' remove a restrição.",
    )
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_editar(
        self,
        interaction: discord.Interaction,
        evento: str,
        nome: str = None,
        descricao: str = None,
        duracao: str = None,
        premio: str = None,
        imagem: str = None,
        cargos: str = None,
    ):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        atualizacoes = {}
        if nome is not None:
            if not nome.strip():
                return await interaction.response.send_message("❌ O nome não pode ficar vazio.", ephemeral=True)
            atualizacoes["name"] = nome.strip()[:100]
        if descricao is not None:
            atualizacoes["description"] = None if descricao.strip() == "-" else descricao.strip()[:3500]
        if imagem is not None:
            if imagem.strip() == "-":
                atualizacoes["image_url"] = None
            elif not imagem.lower().startswith(("http://", "https://")):
                return await interaction.response.send_message(
                    "❌ A imagem precisa ser uma URL http(s)://.", ephemeral=True
                )
            else:
                atualizacoes["image_url"] = imagem.strip()
        if duracao is not None:
            if duracao.strip().lower() in ("manual", "nenhum", "off", "sem prazo"):
                atualizacoes["closes_at"] = None
            else:
                try:
                    atualizacoes["closes_at"] = parse_quando(duracao).isoformat()
                except ValueError as erro:
                    return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        config = dict(ev.get("config") or {})
        config_mudou = False
        if premio is not None:
            if premio.strip() == "-":
                config.pop("premio", None)
            else:
                config["premio"] = premio.strip()[:200]
            config_mudou = True

        if cargos is not None:
            config["cargos"] = []
            if cargos.strip() != "-":
                import re
                matches = re.findall(r'<@&(\d+)>|@(\S+)', cargos)
                role_ids = set()
                for id_str, nome in matches:
                    if id_str:
                        try:
                            role_id = int(id_str)
                            role = interaction.guild.get_role(role_id)
                            if role:
                                role_ids.add(role_id)
                        except ValueError:
                            pass
                    elif nome:
                        for role in interaction.guild.roles:
                            if role.name == nome and not role.is_default():
                                role_ids.add(role.id)
                if role_ids:
                    config["cargos"] = list(role_ids)
            config_mudou = True

        if config_mudou:
            atualizacoes["config"] = config

        if not atualizacoes:
            return await interaction.response.send_message(
                "⚠️ Nada para editar. Informe ao menos um campo.", ephemeral=True
            )

        try:
            self.bot.supabase.table("events").update(atualizacoes).eq("id", ev["id"]).execute()
        except Exception as e:
            return await interaction.response.send_message(f"❌ Erro ao salvar: `{e}`", ephemeral=True)

        ev.update(atualizacoes)
        await interaction.response.send_message("✅ Evento atualizado.", ephemeral=True)
        await self.refresh_anuncio(ev)

    @evento.command(name="encerrar", description="Fecha as inscrições (sem sortear)")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(evento="Evento (ID ou nome)")
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_encerrar(self, interaction: discord.Interaction, evento: str):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        if not self.claim(ev["id"], "aberto", "encerrado"):
            return await interaction.response.send_message(
                "❌ Este evento não está com inscrições abertas.", ephemeral=True
            )

        ev["status"] = "encerrado"
        total = len(self.participantes(ev["id"]))

        await interaction.response.send_message(
            f"✅ Inscrições encerradas com **{total}** participante(s). "
            f"Use `/evento sortear` quando quiser realizar o sorteio.",
            ephemeral=True,
        )

        await self.refresh_anuncio(ev)

        canal = self.canal_de(ev)
        if canal:
            try:
                await canal.send(embed=discord.Embed(
                    title=f"🔒 {ev['name']} — inscrições encerradas",
                    description=f"**{total}** participante(s) inscrito(s). Aguarde o sorteio.",
                    color=0xF1C40F,
                ))
            except Exception:
                pass

    @evento.command(name="sortear", description="Realiza o sorteio (encerra as inscrições se preciso)")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(
        evento="Evento (ID ou nome)",
        refazer="Sortear de novo, apagando o resultado anterior",
    )
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_sortear(self, interaction: discord.Interaction, evento: str, refazer: bool = False):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        if ev["status"] == "cancelado":
            return await interaction.response.send_message("❌ Este evento foi cancelado.", ephemeral=True)
        if ev["status"] == "sorteado" and not refazer:
            return await interaction.response.send_message(
                "⚠️ Este evento já foi sorteado. Use `refazer: true` para sortear novamente.",
                ephemeral=True,
            )

        participantes = self.participantes(ev["id"])
        minimo = MINIMO_PARTICIPANTES.get(ev["type"], 1)
        if len(participantes) < minimo:
            return await interaction.response.send_message(
                f"❌ Este evento precisa de pelo menos **{minimo}** participante(s) "
                f"e há apenas **{len(participantes)}**.",
                ephemeral=True,
            )

        # Fecha as inscrições antes de sortear (evita entrada no meio do sorteio).
        if ev["status"] == "aberto":
            self.claim(ev["id"], "aberto", "encerrado")
            ev["status"] = "encerrado"

        await interaction.response.defer(ephemeral=True, thinking=True)

        try:
            await self.realizar_sorteio(ev, participantes)
        except ValueError as erro:
            return await interaction.followup.send(f"❌ {erro}", ephemeral=True)
        except Exception as e:
            print(f"⚠️ [EVENTOS] Erro no sorteio manual: {e}")
            return await interaction.followup.send(f"❌ Erro ao sortear: `{e}`", ephemeral=True)

        if ev["type"] == "pareamento":
            detalhe = "Os resultados foram enviados por DM (quem não recebeu pode usar `/evento resultado`)."
        else:
            detalhe = "Os vencedores foram anunciados no canal do evento."
        await interaction.followup.send(
            f"✅ Sorteio de **{ev['name']}** realizado com **{len(participantes)}** participante(s).\n{detalhe}",
            ephemeral=True,
        )

    @evento.command(name="cancelar", description="Cancela um evento (mantém o histórico)")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(
        evento="Evento (ID ou nome)",
        confirmar="Precisa ser true para cancelar de verdade",
    )
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_cancelar(self, interaction: discord.Interaction, evento: str, confirmar: bool = False):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        if ev["status"] == "cancelado":
            return await interaction.response.send_message("ℹ️ Este evento já está cancelado.", ephemeral=True)
        if not confirmar:
            return await interaction.response.send_message(
                f"⚠️ Para cancelar **{ev['name']}**, repita o comando com `confirmar: true`.\n"
                "As inscrições e resultados deixam de ficar disponíveis.",
                ephemeral=True,
            )

        self.bot.supabase.table("events").update({"status": "cancelado"}).eq("id", ev["id"]).execute()
        ev["status"] = "cancelado"
        await interaction.response.send_message(f"🚫 Evento **{ev['name']}** cancelado.", ephemeral=True)
        await self.refresh_anuncio(ev)

    @evento.command(name="excluir", description="Apaga o evento, as inscrições e os resultados")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(
        evento="Evento (ID ou nome)",
        confirmar="Precisa ser true para apagar de verdade",
    )
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_excluir(self, interaction: discord.Interaction, evento: str, confirmar: bool = False):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        if not confirmar:
            return await interaction.response.send_message(
                f"⚠️ Isso apaga **{ev['name']}** e todos os dados dele. "
                "Repita com `confirmar: true`.",
                ephemeral=True,
            )

        await interaction.response.defer(ephemeral=True, thinking=True)

        canal = self.pegar_canal(ev)
        if canal and ev.get("message_id"):
            try:
                mensagem = await canal.fetch_message(int(ev["message_id"]))
                await mensagem.delete()
            except Exception:
                pass

        try:
            self.bot.supabase.table("events").delete().eq("id", ev["id"]).execute()
        except Exception as e:
            return await interaction.followup.send(f"❌ Erro ao excluir: `{e}`", ephemeral=True)

        await interaction.followup.send(f"🗑️ Evento **{ev['name']}** excluído.", ephemeral=True)

    @evento.command(name="info", description="Mostra os detalhes do evento e sua inscrição")
    @app_commands.describe(evento="Evento (ID ou nome)")
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_info(self, interaction: discord.Interaction, evento: str):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        participantes = self.participantes(ev["id"])
        inscrito = any(str(p["user_id"]) == str(interaction.user.id) for p in participantes)

        extra = None
        if ev["status"] == "aberto":
            extra = ("👤 Sua situação", "✅ Inscrito" if inscrito else "❌ Não inscrito")
        embed = self.montar_embed(ev, len(participantes), extra)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @evento.command(name="participantes", description="Lista os inscritos no evento")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(evento="Evento (ID ou nome)")
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_participantes(self, interaction: discord.Interaction, evento: str):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        participantes = self.participantes(ev["id"])
        if not participantes:
            return await interaction.response.send_message(
                "📭 Nenhum participante inscrito ainda.", ephemeral=True
            )

        linhas = []
        for i, p in enumerate(participantes, start=1):
            quando = parse_dt(p.get("joined_at"))
            entrada = f"`{i:02d}.` <@{p['user_id']}>"
            if quando:
                entrada += f" — {ts(quando, 'R')}"
            linhas.append(entrada)

        embeds = self.embeds_lista(
            f"👥 Inscritos — {ev['name']}",
            linhas,
            color=0x3498DB,
            rodape=f"Total: {len(participantes)} • ID {id_curto(ev)}",
        )
        await interaction.response.send_message(
            embeds=embeds,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @evento.command(name="resultado", description="Mostra o seu resultado (privado)")
    @app_commands.describe(evento="Evento (ID ou nome)")
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_resultado(self, interaction: discord.Interaction, evento: str):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        if ev["status"] != "sorteado":
            return await interaction.response.send_message(
                "⏳ O sorteio deste evento ainda não foi realizado.", ephemeral=True
            )

        res = (
            self.bot.supabase.table("event_results")
            .select("*")
            .eq("event_id", ev["id"])
            .eq("user_id", str(interaction.user.id))
            .maybe_single()
            .execute()
        )
        resultado = res.data
        if not resultado:
            inscritos = self.participantes(ev["id"])
            if any(str(p["user_id"]) == str(interaction.user.id) for p in inscritos):
                mensagem = "🍀 Você participou, mas não foi sorteado desta vez."
                if ev["type"] == "pareamento":
                    mensagem = "⚠️ Não encontrei seu resultado. Fale com a administração."
            else:
                mensagem = "❌ Você não participou deste evento."
            return await interaction.response.send_message(mensagem, ephemeral=True)

        if ev["type"] == "pareamento" and not resultado.get("target_id"):
            return await interaction.response.send_message(
                "⚠️ Não encontrei seu resultado. Fale com a administração.", ephemeral=True
            )

        if ev["type"] == "pareamento":
            embed = discord.Embed(
                title=f"🎁 Seu resultado — {ev['name']}",
                description=f"Você tirou:\n# <@{resultado['target_id']}>\n\n*Não conte para ninguém.*",
                color=0x2ECC71,
            )
        else:
            embed = discord.Embed(
                title=f"🏆 Seu resultado — {ev['name']}",
                description=f"Você ficou em **{resultado.get('position')}º lugar**!",
                color=0xF1C40F,
            )
            if resultado.get("prize"):
                embed.add_field(name="🎁 Prêmio", value=str(resultado["prize"])[:200], inline=False)

        embed.set_footer(text=f"ID {id_curto(ev)} • visível apenas para você")
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @evento.command(name="resultados", description="Mostra todos os resultados do evento (admin)")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(evento="Evento (ID ou nome)")
    @app_commands.autocomplete(evento=autocompletar_evento)
    async def evento_resultados(self, interaction: discord.Interaction, evento: str):
        try:
            ev = self.resolver_evento(interaction.guild_id, evento)
        except LookupError as erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

        resultados = self.resultados(ev["id"])
        if ev["status"] != "sorteado" or not resultados:
            return await interaction.response.send_message(
                "⏳ Este evento ainda não tem resultados.", ephemeral=True
            )

        if ev["type"] == "pareamento":
            linhas = [
                f"<@{r['user_id']}> → <@{r['target_id']}>"
                for r in resultados if r.get("target_id")
            ]
            titulo = f"🔐 Pareamentos — {ev['name']}"
            aviso = "⚠️ Confidencial: só você está vendo esta lista."
        else:
            linhas = [
                f"**{r['position']}º** — <@{r['user_id']}>"
                for r in sorted(resultados, key=lambda x: x.get("position") or 0)
            ]
            titulo = f"🏆 Vencedores — {ev['name']}"
            aviso = None

        embeds = self.embeds_lista(
            titulo,
            linhas,
            color=0x3498DB,
            rodape=f"Total: {len(resultados)} • ID {id_curto(ev)}",
        )
        if aviso:
            embeds[0].description = f"{aviso}\n\n{embeds[0].description}"

        await interaction.response.send_message(
            embeds=embeds,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @evento.command(name="listar", description="Lista os eventos recentes do servidor")
    async def evento_listar(self, interaction: discord.Interaction):
        try:
            res = (
                self.bot.supabase.table("events")
                .select("id,name,type,status,created_at,config")
                .eq("guild_id", interaction.guild_id)
                .order("created_at", desc=True)
                .limit(20)
                .execute()
            )
            eventos = res.data or []
        except Exception as e:
            return await interaction.response.send_message(f"❌ Erro ao listar: `{e}`", ephemeral=True)

        if not eventos:
            return await interaction.response.send_message(
                "📭 Nenhum evento criado neste servidor ainda.\nUse `/evento criar` para começar.",
                ephemeral=True,
            )

        ids = [e["id"] for e in eventos]
        contagem = {}
        try:
            partes = (
                self.bot.supabase.table("event_participants")
                .select("event_id")
                .in_("event_id", ids)
                .execute()
            ).data or []
            for p in partes:
                contagem[p["event_id"]] = contagem.get(p["event_id"], 0) + 1
        except Exception:
            pass

        linhas = []
        for ev in eventos:
            emoji, rotulo, _ = STATUS_INFO.get(ev["status"], ("⚪", ev["status"], 0))
            tipo = TIPOS.get(ev["type"], {"emoji": "🎉", "nome": ev["type"]})
            linhas.append(
                f"{emoji} **{ev['name']}** • `{id_curto(ev)}`\n"
                f"└ {tipo['emoji']} {tipo['nome']} • {rotulo} • "
                f"👥 {contagem.get(ev['id'], 0)} inscrito(s)"
            )

        embed = discord.Embed(
            title="🎉 Eventos recentes",
            description="\n".join(linhas),
            color=0x3498DB,
        )
        embed.set_footer(text="Use /evento info com o ID ou nome para ver detalhes")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @evento.command(name="help", description="Guia completo de como o sistema de eventos funciona")
    async def evento_help(self, interaction: discord.Interaction):
        try:
            paginas = montar_paginas_ajuda()
        except Exception as e:
            return await interaction.response.send_message(
                f"❌ Não consegui montar o guia: `{e}`", ephemeral=True
            )

        view = AjudaEventosView(paginas, interaction.user.id)
        await interaction.response.send_message(
            embed=view.embed_atual(), view=view, ephemeral=True
        )

    # ---------- utilitários de apresentação ----------

    def embeds_lista(self, titulo, linhas, color=0x3498DB, rodape=None):
        embeds = []
        for i in range(0, len(linhas), POR_EMBED):
            embed = discord.Embed(
                title=titulo if i == 0 else f"{titulo} (cont.)",
                description="\n".join(linhas[i:i + POR_EMBED]),
                color=color,
            )
            if rodape:
                embed.set_footer(text=rodape)
            embeds.append(embed)
            if len(embeds) >= 10:
                break
        if len(linhas) > POR_EMBED * 10:
            embeds[-1].set_footer(text="Mostrando os 200 primeiros participantes.")
        return embeds

    # ---------- erros ----------

    @evento_criar.error
    @evento_editar.error
    @evento_encerrar.error
    @evento_sortear.error
    @evento_cancelar.error
    @evento_excluir.error
    @evento_info.error
    @evento_participantes.error
    @evento_resultado.error
    @evento_resultados.error
    @evento_listar.error
    @evento_help.error
    async def erro_evento(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingPermissions):
            mensagem = "❌ Você precisa da permissão **Gerenciar Mensagens** para isso."
        else:
            print(f"⚠️ [EVENTOS] {type(error).__name__}: {error}")
            mensagem = f"❌ Ocorreu um erro: `{error}`"

        try:
            if interaction.response.is_done():
                await interaction.followup.send(mensagem, ephemeral=True)
            else:
                await interaction.response.send_message(mensagem, ephemeral=True)
        except Exception:
            pass


async def setup(bot):
    await bot.add_cog(Eventos(bot))
