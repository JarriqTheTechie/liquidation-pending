import { useEffect, useRef } from "react";

export type RoomUse =
  | { kind: "only" | "start"; label: string }
  | { kind: "door"; id: string; room: string; label: string }
  | { kind: "rule" | "scenario"; id: string; path: string; label: string }
  | { kind: "rules-state"; path: string; label: string }
  | { kind: "encounter" | "preset"; id: string; label: string };

export type RoomDeletionReview = {
  room: string;
  name: string;
  fingerprint: string;
  blockers: RoomUse[];
};

export function RoomDeletion({ review, busy, close, follow, confirm }: {
  review: RoomDeletionReview;
  busy: boolean;
  close: () => void;
  follow: (use: RoomUse) => void;
  confirm: () => void;
}) {
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => { closeButton.current?.focus(); }, []);
  const blocked = review.blockers.length > 0;

  return <div className="modal-back" data-studio-overlay>
    <section className="modal" role="dialog" aria-modal="true" aria-labelledby="room-delete-title"
      onKeyDown={event => {
        if (event.key === "Escape" && !busy) {
          event.stopPropagation();
          close();
        }
      }}>
      <h2 id="room-delete-title">Delete {review.name}?</h2>
      {blocked ? <>
        <p>Resolve these room references before deleting.</p>
        <h3>Used by</h3>
        <ul>{review.blockers.map((use, index) => <li key={index}>
          {use.kind === "only" ? use.label :
            <button disabled={busy} onClick={() => follow(use)}>{use.label}</button>}
        </li>)}</ul>
      </> : <p>The room and its Scene settings will be removed. You can undo this edit while the project stays open.</p>}
      <footer>
        <button ref={closeButton} disabled={busy} onClick={close}>{blocked ? "Close" : "Cancel"}</button>
        {!blocked && <button className="primary" disabled={busy} onClick={confirm}>Delete room</button>}
      </footer>
    </section>
  </div>;
}
