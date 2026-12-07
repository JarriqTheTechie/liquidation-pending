import {useLayoutEffect, useRef, useState} from "react";

export function RenameObjectDialog({name, onRename, onCancel, onReset}: {
  name: string;
  onRename: (name: string) => void;
  onCancel: () => void;
  onReset?: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState(name);

  useLayoutEffect(() => {
    const element = dialog.current!;
    element.showModal();
    input.current?.select();
    return () => element.close();
  }, []);

  return <dialog ref={dialog} className="modal scene-rename-dialog" aria-label="Rename object"
    data-studio-overlay="rename-object" onCancel={event => {event.preventDefault(); onCancel();}}>
    <form onSubmit={event => {
      event.preventDefault();
      if (value.trim()) onRename(value.trim());
    }}>
      <h2>Rename object</h2>
      <label className="field">Object name
        <input ref={input} autoFocus value={value} onChange={event => setValue(event.target.value)}/>
      </label>
      <footer>
        {onReset && <button type="button" onClick={onReset}>Reset name</button>}
        <button type="button" onClick={onCancel}>Cancel</button>
        <button className="primary" type="submit" disabled={!value.trim()}>Rename</button>
      </footer>
    </form>
  </dialog>;
}
