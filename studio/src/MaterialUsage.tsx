export function MaterialUsage({files}:{files?:string[]}) {
  if (!files) return null;
  return <details><summary>Used by ({files.length})</summary>
    {files.length ? <ul>{files.map(file=><li key={file}>{file}</li>)}</ul> : <small>Available to assign.</small>}
  </details>;
}
