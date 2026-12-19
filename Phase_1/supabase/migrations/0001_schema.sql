-- Phase 1 schema. Row Level Security is ON for every table and there are
-- no policies: the browser can read nothing directly. Only the Flask backend,
-- using the secret (service) key, reads and writes.
-- Missing data stays NULL; the app shows "Not available".

create table competitions (
  id               bigint generated always as identity primary key,
  name             text not null,
  country          text,
  type             text,                       -- league, cup, international
  is_international boolean not null default false
);
create unique index competitions_name_country_uq on competitions (name, coalesce(country, ''));

create table teams (
  id          bigint generated always as identity primary key,
  name        text not null,
  country     text,
  is_national boolean not null default false
);
create unique index teams_name_country_uq on teams (name, coalesce(country, ''), is_national);

-- Cleaning: every spelling variant points to one team.
create table team_aliases (
  alias   text not null,
  source  text not null,
  team_id bigint not null references teams (id),
  primary key (alias, source)
);

-- Maps a provider's ids to ours.
create table provider_ids (
  provider    text not null,
  entity      text not null check (entity in ('team', 'competition', 'match')),
  external_id text not null,
  internal_id bigint not null,
  primary key (provider, entity, external_id)
);

create table matches (
  id                bigint generated always as identity primary key,
  competition_id    bigint not null references competitions (id),
  season            text,
  match_date        date not null,
  kickoff_at        timestamptz,               -- NULL for most history (dates only)
  home_team_id      bigint not null references teams (id),
  away_team_id      bigint not null references teams (id),
  neutral           boolean not null default false,
  status            text not null default 'scheduled'
                    check (status in ('scheduled', 'live', 'finished', 'postponed', 'cancelled')),
  minute            int,
  home_score        int,                       -- final score, may include extra time
  away_score        int,
  home_score_90     int,                       -- 90-minute score, used for accuracy
  away_score_90     int,
  went_beyond_90    boolean,                   -- extra time or penalties; NULL = unknown
  home_red          int,
  away_red          int,
  source            text not null,
  events_fetched_at timestamptz,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  check (home_team_id <> away_team_id),
  unique (competition_id, match_date, home_team_id, away_team_id)
);
create index matches_date_idx on matches (match_date);
create index matches_home_idx on matches (home_team_id, match_date);
create index matches_away_idx on matches (away_team_id, match_date);

create table match_events (
  id             bigint generated always as identity primary key,
  match_id       bigint not null references matches (id) on delete cascade,
  minute         int,
  extra_minute   int,
  type           text not null check (type in (
                   'goal', 'own_goal', 'penalty', 'missed_penalty', 'yellow_card',
                   'red_card', 'second_yellow', 'substitution', 'var', 'other')),
  team_id        bigint references teams (id),
  player         text,
  related_player text
);
create index match_events_match_idx on match_events (match_id);

create table team_ratings (
  team_id       bigint not null references teams (id),
  model_version text not null,
  as_of         date not null,
  elo           numeric not null,
  attack        numeric,
  defence       numeric,
  primary key (team_id, model_version, as_of)
);

-- Pre-match predictions: saved once before kickoff, never changed.
create table predictions (
  id            bigint generated always as identity primary key,
  match_id      bigint not null references matches (id),
  model_version text not null,
  p_home        numeric(6, 5) not null check (p_home between 0 and 1),
  p_draw        numeric(6, 5) not null check (p_draw between 0 and 1),
  p_away        numeric(6, 5) not null check (p_away between 0 and 1),
  score_home    int not null,
  score_away    int not null,
  kickoff_at    timestamptz not null,          -- copied from the match at save time
  created_at    timestamptz not null default now(),
  unique (match_id, model_version),
  check (abs(p_home + p_draw + p_away - 1) < 0.001)
);

create function predictions_guard() returns trigger language plpgsql as $$
begin
  if tg_op = 'INSERT' then
    new.created_at := now();
    if new.created_at >= new.kickoff_at then
      raise exception 'prediction must be saved before kickoff';
    end if;
    return new;
  end if;
  raise exception 'predictions are never changed or deleted';
end $$;

create trigger predictions_insert_guard before insert on predictions
  for each row execute function predictions_guard();
create trigger predictions_change_guard before update or delete on predictions
  for each row execute function predictions_guard();

-- Separate, changing predictions during a match.
create table live_predictions (
  match_id        bigint not null references matches (id),
  model_version   text not null,
  p_home          numeric(6, 5) not null,
  p_draw          numeric(6, 5) not null,
  p_away          numeric(6, 5) not null,
  score_home      int,
  score_away      int,
  minute          int,
  red_cards_known boolean not null default false,
  updated_at      timestamptz not null default now(),
  primary key (match_id, model_version)
);

-- Provider response cache. locked_until lets one request refresh while others wait.
create table api_cache (
  cache_key    text primary key,
  payload      jsonb,
  fetched_at   timestamptz,
  expires_at   timestamptz,
  locked_until timestamptz
);

create table api_usage (
  provider      text not null,
  day           date not null,
  request_count int not null default 0,
  primary key (provider, day)
);

create table rate_limits (
  client_hash  text not null,
  window_start timestamptz not null,
  hits         int not null default 0,
  primary key (client_hash, window_start)
);

create table import_runs (
  id            bigint generated always as identity primary key,
  source        text not null,
  started_at    timestamptz not null default now(),
  finished_at   timestamptz,
  rows_read     int,
  rows_loaded   int,
  rows_rejected int
);

create table import_rejections (
  id       bigint generated always as identity primary key,
  run_id   bigint not null references import_runs (id),
  row_data jsonb,
  reason   text not null
);

alter table competitions       enable row level security;
alter table teams              enable row level security;
alter table team_aliases       enable row level security;
alter table provider_ids       enable row level security;
alter table matches            enable row level security;
alter table match_events       enable row level security;
alter table team_ratings       enable row level security;
alter table predictions        enable row level security;
alter table live_predictions   enable row level security;
alter table api_cache          enable row level security;
alter table api_usage          enable row level security;
alter table rate_limits        enable row level security;
alter table import_runs        enable row level security;
alter table import_rejections  enable row level security;
