CREATE TABLE players (
    id text PRIMARY KEY NOT NULL, name text NOT NULL, events text NOT NULL
);
CREATE TABLE teams (
    id text PRIMARY KEY NOT NULL, name text NOT NULL, events text NOT NULL
);
CREATE TABLE seasons (
    team_id text NOT NULL REFERENCES teams(id),
    season_id text NOT NULL, division text NOT NULL, events text NOT NULL,
    PRIMARY KEY (team_id, season_id)
);
CREATE TABLE registrations (
    team_id text NOT NULL,
    season_id text NOT NULL,
    reg_no integer NOT NULL CHECK (reg_no >= 0),
    player_id text NOT NULL REFERENCES players(id),
    shirt integer NOT NULL CHECK (shirt BETWEEN 1 AND 99),
    position text NOT NULL,
    starts_at text NOT NULL,
    ends_at text CHECK (ends_at > starts_at),
    events text NOT NULL,
    PRIMARY KEY (team_id, season_id, reg_no),
    FOREIGN KEY (team_id, season_id)
        REFERENCES seasons(team_id, season_id)
);
CREATE UNIQUE INDEX active_shirt ON registrations(team_id, season_id, shirt)
    WHERE ends_at IS NULL;
CREATE UNIQUE INDEX active_player ON registrations(player_id, season_id)
    WHERE ends_at IS NULL;
CREATE INDEX career ON registrations(player_id, starts_at);
CREATE TABLE matches (
    id text PRIMARY KEY NOT NULL, kickoff text NOT NULL,
    home_id text NOT NULL REFERENCES teams(id),
    away_id text NOT NULL REFERENCES teams(id),
    events text NOT NULL,
    CHECK (home_id <> away_id)
);
CREATE TABLE appearances (
    match_id text NOT NULL REFERENCES matches(id),
    appearance_no integer NOT NULL CHECK (appearance_no >= 0),
    team_id text NOT NULL, season_id text NOT NULL, reg_no integer NOT NULL,
    shirt integer NOT NULL CHECK (shirt BETWEEN 1 AND 99),
    goals integer NOT NULL CHECK (goals >= 0),
    events text NOT NULL,
    PRIMARY KEY (match_id, appearance_no),
    UNIQUE (match_id, team_id, season_id, reg_no),
    FOREIGN KEY (team_id, season_id, reg_no)
        REFERENCES registrations(team_id, season_id, reg_no)
);
CREATE INDEX match_history ON appearances(team_id, season_id, reg_no);
CREATE TABLE cup_revision (
    singleton integer PRIMARY KEY CHECK (singleton = 1),
    revision integer NOT NULL
);
INSERT INTO cup_revision VALUES (1, 0);
