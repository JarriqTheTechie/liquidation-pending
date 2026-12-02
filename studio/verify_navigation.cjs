// Shared desktop navigation for the full-width and compact Studio window.
const tab = (page, name, group) => (group ? page.getByRole("tablist", {name:group, exact:true}) : page)
  .getByRole("tab", {name, exact:true});

async function workflow(page, name) {
  const tools = page.getByRole("button", {name:"Tools", exact:true});
  if (await tools.isVisible()) {
    await tools.click();
    const item = ({Build:"Room tools",Gameplay:"Gameplay tools",Playtest:"Playtest tools"})[name] ?? name;
    await page.getByRole("menuitem", {name:item, exact:true}).click();
    return;
  }
  const picker = page.getByRole("button", {name:"Workflow", exact:true});
  if (await picker.isVisible()) {
    await picker.click();
    await page.getByRole("menuitem", {name, exact:true}).click();
  } else {
    await page.getByRole("navigation", {name:"Studio workflows"}).getByRole("button", {name, exact:true}).click();
  }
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
