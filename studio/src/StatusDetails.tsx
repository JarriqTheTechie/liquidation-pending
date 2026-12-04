import { useRef, useState } from "react";

export function StatusDetails({message}: {message: string}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [copied,setCopied] = useState(false);
  return <>
    <button type="button" onClick={()=>{
      setCopied(false);
      const details = dialog.current;
      if (!details) return;
      details.showModal();
      details.dataset.studioOverlay = "status";
    }}>Details</button>
    <dialog ref={dialog} className="studio-status-details" aria-label="Status details"
      onClose={event=>delete event.currentTarget.dataset.studioOverlay}>
      <h2>Status details</h2>
      <pre tabIndex={0}>{message}</pre>
      <footer>
        <button type="button" onClick={()=>void navigator.clipboard.writeText(message)
          .then(()=>setCopied(true),()=>dialog.current?.querySelector("pre")?.focus())}>{copied?"Copied":"Copy details"}</button>
        <button type="button" onClick={()=>dialog.current?.close()}>Close</button>
      </footer>
    </dialog>
  </>;
}
