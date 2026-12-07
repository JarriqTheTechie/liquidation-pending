export type AssetRow = {kind: "file" | "folder"; path: string; depth: number};

type Folder = {folders: Map<string, Folder>; files: string[]};

export function folderRows(files: string[], isExpanded: (path: string) => boolean): AssetRow[] {
  const root: Folder = {folders: new Map(), files: []};
  for (const file of files) {
    let parent = root;
    for (const name of file.split("/").slice(0, -1)) {
      let child = parent.folders.get(name);
      if (!child) {
        child = {folders: new Map(), files: []};
        parent.folders.set(name, child);
      }
      parent = child;
    }
    parent.files.push(file);
  }

  const rows: AssetRow[] = [];
  function visit(parent: Folder, prefix: string, depth: number) {
    for (const name of [...parent.folders.keys()].sort((a, b) => a.localeCompare(b))) {
      const path = prefix + name;
      rows.push({kind: "folder", path, depth});
      if (isExpanded(path)) visit(parent.folders.get(name)!, path + "/", depth + 1);
    }
    for (const path of parent.files) rows.push({kind: "file", path, depth});
  }
  visit(root, "", 0);
  return rows;
}
