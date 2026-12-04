// Shared desktop navigation for the full-width and compact Studio window.
const tab = (page, name, group) => (group ? page.getByRole("tablist", {name:group, exact:true}) : page)
  .getByRole("tab", {name, exact:true});

async function workflow(page, name) {
  if (name === "Build") {
    await page.getByRole("button", {name:"Tools", exact:true}).click();
    await page.getByRole("menuitem", {name:"Room tools", exact:true}).click();
    return;
  }
  await page.getByRole("navigation", {name:"Studio workspaces"})
    .getByRole("button", {name:name==="Art"?"Assets":name, exact:true}).click();
}
async function projectAction(page, name) {
  await page.getByRole("button", {name:"Project",exact:true}).click();
  await page.getByRole("menuitem", {name,exact:true}).click();
}
async function settings(page, purpose) {
  await workflow(page,"Gameplay");
  await tab(page,"Settings","Gameplay purposes").click();
  await tab(page,purpose,"Settings categories").click();
}
async function animationAsset(page, asset) {
  await workflow(page,"Animation");
  await tab(page,"Clips & Poses","Animation purposes").click();
  await tab(page,asset,"Animation assets").click();
}
module.exports = {tab, workflow, projectAction, settings, animationAsset};
