import type { ReactNode } from "react";
import { Icon } from "./Icon";

export type PlaytestHubProps = {
  roomName: string;
  gameTitle: string;
  hasStartMenu: boolean;
  fighterProject: boolean;
  playing: boolean;
  disabled: boolean;
  playSelection: string;
  playTargetName: string;
  playLabel: string;
  onSelectTarget: (target: string) => void;
  onPlay: (target?: string) => void;
  levels: { id: string; name: string }[];
  currentRoomId: string;
  encounters: { id: string; name: string }[];
  matches: { id: string; name: string }[];
  presets: { id: string; name: string }[];
  matchModeControl?: ReactNode;
  storyPresetsEditor?: ReactNode;
  draftChecks?: ReactNode;
};

export function PlaytestHub({
  roomName,
  gameTitle,
  hasStartMenu,
  fighterProject,
  playing,
  disabled,
  playSelection,
  playTargetName,
  playLabel,
  onSelectTarget,
  onPlay,
  levels,
  currentRoomId,
  encounters,
  matches,
  presets,
  matchModeControl,
  storyPresetsEditor,
  draftChecks,
}: PlaytestHubProps) {
  const locked = disabled || playing;
  const quickFights = (fighterProject ? matches : encounters).slice(0, 4);
  const fightPrefix = fighterProject ? "match:" : "battle:";

  return (
    <div className="ta-playtest-hub">
      <div className="ta-hub-inner">
        {playing && (
          <div className="ta-status-banner" role="status">
            <span className="ta-status-dot" aria-hidden="true" />
            <span>The game is running. Use Stop in the toolbar to end the playtest.</span>
          </div>
        )}

        <section className="ta-section" aria-label="Quick launch playtest">
          <div className="ta-section-head">
            <span className="ta-eyebrow">Quick Launch Deck</span>
            <span className="ta-section-hint">One-click runtime launch</span>
          </div>
          <div className="ta-launch-deck">
            <button
              type="button"
              className={`ta-launch-card${playSelection === "campaign" ? " is-selected" : ""}`}
              disabled={locked}
              onClick={() => onPlay("campaign")}
            >
              <span className="ta-launch-top">
                <span className="ta-eyebrow">Campaign</span>
                <span className="ta-pill is-accent">
                  {hasStartMenu ? "Starts at Title Menu" : "Starts at starting room"}
                </span>
              </span>
              <strong className="ta-launch-title">Whole game</strong>
              <span className="ta-launch-sub">{gameTitle || "Full project run"}</span>
              <span className="ta-launch-cta">
                <Icon name="play" size={12} />
                Launch
              </span>
            </button>

            {!fighterProject && (
              <button
                type="button"
                className={`ta-launch-card${playSelection === "current" ? " is-selected" : ""}`}
                disabled={locked}
                onClick={() => onPlay("current")}
              >
                <span className="ta-launch-top">
                  <span className="ta-eyebrow">Room</span>
                  <span className="ta-pill">Instant test</span>
                </span>
                <strong className="ta-launch-title">Current room</strong>
                <span className="ta-launch-sub">{roomName || currentRoomId}</span>
                <span className="ta-launch-cta">
                  <Icon name="play" size={12} />
                  Launch
                </span>
              </button>
            )}

            {quickFights.map((item) => {
              const target = fightPrefix + item.id;
              const label = item.name.trim() || item.id;
              return (
                <button
                  key={target}
                  type="button"
                  className={`ta-launch-card${playSelection === target ? " is-selected" : ""}`}
                  disabled={locked}
                  onClick={() => onPlay(target)}
                >
                  <span className="ta-launch-top">
                    <span className="ta-eyebrow">{fighterProject ? "Match" : "Encounter"}</span>
                    <span className="ta-pill">Quick fight</span>
                  </span>
                  <strong className="ta-launch-title">{label}</strong>
                  <span className="ta-launch-sub">{fighterProject ? "Match preset" : "Combat encounter"}</span>
                  <span className="ta-launch-cta">
                    <Icon name="play" size={12} />
                    Fight
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        <section className="ta-card ta-accent-top ta-target-card" aria-label="Playtest target and options">
          <div className="ta-card-head">
            <div>
              <span className="ta-eyebrow">Target &amp; Options</span>
              <h3>Playtest run configuration</h3>
            </div>
            <span className="ta-pill">{playing ? "Running" : "Ready"}</span>
          </div>

          <div className="story-action-row play-target-actions ta-target-controls">
            <label className="field">
              Play target
              <select
                aria-label="Play target"
                value={playSelection}
                disabled={locked}
                onChange={(e) => onSelectTarget(e.target.value)}
              >
                {!fighterProject && <option value="current">Current room · {roomName}</option>}
                <option value="campaign">Whole game</option>
                {!fighterProject && levels.length > 1 && (
                  <optgroup label="Other rooms">
                    {levels
                      .filter((l) => l.id !== currentRoomId || playSelection === "room:" + l.id)
                      .map((l) => (
                        <option key={l.id} value={"room:" + l.id}>
                          {l.name || l.id}
                        </option>
                      ))}
                  </optgroup>
                )}
                {!fighterProject && presets.length > 0 && (
                  <optgroup label="Story presets">
                    {presets.map((preset) => (
                      <option key={preset.id} value={"preset:" + preset.id}>
                        {preset.name.trim() || preset.id}
                      </option>
                    ))}
                  </optgroup>
                )}
                {!fighterProject && encounters.length > 0 && (
                  <optgroup label="Combat encounters">
                    {encounters.map((encounter) => (
                      <option key={encounter.id} value={"battle:" + encounter.id}>
                        {encounter.name.trim() || encounter.id}
                      </option>
                    ))}
                  </optgroup>
                )}
                {fighterProject && matches.length > 0 && (
                  <optgroup label="Match presets">
                    {matches.map((match) => (
                      <option key={match.id} value={"match:" + match.id}>
                        {match.name.trim() || match.id}
                      </option>
                    ))}
                  </optgroup>
                )}
              </select>
            </label>

            {matchModeControl}

            <button
              type="button"
              className="primary ta-play-btn"
              disabled={locked}
              onClick={() => onPlay()}
            >
              <Icon name="play" size={14} />
              Play {playTargetName || playLabel.toLowerCase()}
            </button>
          </div>
        </section>

        {storyPresetsEditor && <section className="ta-card">{storyPresetsEditor}</section>}

        {draftChecks && <section className="ta-card">{draftChecks}</section>}
      </div>
    </div>
  );
}
