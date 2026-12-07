-- ---------------------------------------------------------------------------
-- Sistema de Eventos (inscrição por botão, sorteios e pareamentos)
-- Rode este arquivo no SQL Editor do Supabase antes de usar o /evento.
--
-- O sistema é genérico: "sorteio" escolhe vencedores e "pareamento" entrega
-- uma pessoa para cada inscrito em segredo (amigo oculto, duplas, trocas...).
-- Novos tipos podem ser adicionados apenas no Python, sem mexer no banco.
-- ---------------------------------------------------------------------------

create table if not exists public.events (
  id uuid not null default gen_random_uuid(),
  guild_id bigint not null,
  channel_id bigint not null,
  message_id bigint null,
  name text not null,
  description text null,
  type text not null default 'sorteio',
  status text not null default 'aberto',
  closes_at timestamp with time zone null,
  created_by text null,
  image_url text null,
  config jsonb not null default '{}'::jsonb,
  created_at timestamp with time zone not null default now(),
  drawn_at timestamp with time zone null,
  constraint events_pkey primary key (id)
) TABLESPACE pg_default;

create table if not exists public.event_participants (
  event_id uuid not null references public.events(id) on delete cascade,
  user_id text not null,
  username text null,
  joined_at timestamp with time zone not null default now(),
  constraint event_participants_pkey primary key (event_id, user_id)
) TABLESPACE pg_default;

create table if not exists public.event_results (
  event_id uuid not null references public.events(id) on delete cascade,
  user_id text not null,
  target_id text null,
  position integer null,
  prize text null,
  delivered boolean not null default false,
  created_at timestamp with time zone not null default now(),
  constraint event_results_pkey primary key (event_id, user_id)
) TABLESPACE pg_default;

create index if not exists events_guild_idx on public.events (guild_id, created_at desc);
create index if not exists events_status_idx on public.events (status, closes_at);

-- Mantém o comportamento das demais tabelas do projeto (acesso via chave do bot).
alter table public.events disable row level security;
alter table public.event_participants disable row level security;
alter table public.event_results disable row level security;
