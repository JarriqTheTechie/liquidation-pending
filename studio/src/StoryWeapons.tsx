import {useState} from "react";
import {uid} from "./data";
import {Num} from "./Num";
import {NamedSelect} from "./RoomPaths";
import {revealAfterNavigation, TaskDisclosure} from "./TaskDisclosure";
import type {Story, Weapon} from "./storyData";
import type {RuleDocument} from "./ruleData";
import {RemoveStoryRecord, ruleUses} from "./StoryRemoval";

export function StoryWeapons({story,change,disabled,rules,openRule}:{
  story:Story;change:(edit:(draft:Story)=>void)=>void;disabled:boolean;rules?:RuleDocument;openRule?:(id:string)=>void;
}) {
  const [selected,setSelected]=useState("");
  const weapons=story.shooter?.weapons??{};
  const ids=Object.keys(weapons),id=ids.includes(selected)?selected:ids[0];
  const options=ids.map(id=>({id,label:weapons[id].name}));
  const current=weapons[id];
  const used=[
    ...(story.shooter?.startingWeapon===id && id ? [{
      label:"Starting weapon",open:()=>revealAfterNavigation(()=>
        document.querySelector<HTMLElement>('.story-weapon-editor [aria-label="Starting weapon"]')),
    }] : []),
    ...ruleUses(rules,rule=>/^(weapon|reload|ammunition)\./.test(rule.when.event)&&rule.when.filters?.weapon===id,openRule),
  ];
  function patch(values:Partial<Weapon>) {change(draft=>Object.assign(draft.shooter!.weapons[id],values));}
  function create() {
    const key=uid("weapon",ids);
    change(draft=>{
      const shooter=draft.shooter??={weapons:{}};
      shooter.weapons[key]={name:ids.length?"Weapon "+(ids.length+1):"Blaster",damage:10,range:320,magazine:6,reserve:24,reloadSeconds:1};
      if(!ids.length)shooter.startingWeapon=key;
    });
    setSelected(key);
  }
  return <fieldset disabled={disabled} className="story-weapon-editor">
    <legend>Weapons</legend>
    <p className="quiet">{ids.length?"Choose what the player carries at the start of the game.":"Add a weapon to let the player shoot. The first weapon starts equipped."}</p>
    <button onClick={create}>Add weapon</button>
    {current&&<>
      <NamedSelect label="Starting weapon" value={story.shooter?.startingWeapon??""} options={options} empty="Start unarmed"
        change={key=>change(draft=>{if(key)draft.shooter!.startingWeapon=key;else delete draft.shooter!.startingWeapon;})}/>
      <NamedSelect label="Weapon" value={id} options={options} change={setSelected}/>
      <label className="field">Weapon name<input maxLength={80} value={current.name??""} placeholder={id} onChange={e=>patch({name:e.target.value.trim()?e.target.value:undefined})}/></label>
      <Num label="Damage" min={0.01} max={100000} value={current.damage} change={damage=>patch({damage})}/>
      <TaskDisclosure scope="combat.weapons" name="Weapon tuning">
        <div className="story-fields">
          <Num label="Range (px)" min={1} max={100000} value={current.range} change={range=>patch({range})}/>
          <Num label="Magazine capacity" min={1} max={10000} value={current.magazine} change={magazine=>patch({magazine:Math.round(magazine)})}/>
          <Num label="Reserve ammo" min={0} max={100000} value={current.reserve} change={reserve=>patch({reserve:Math.round(reserve)})}/>
          <Num label="Reload time (s)" min={0.01} max={60} step={0.05} value={current.reloadSeconds} change={reloadSeconds=>patch({reloadSeconds})}/>
          <Num label="Time between shots (s)" min={0} max={60} step={0.01} value={current.fireInterval??0.25} change={fireInterval=>patch({fireInterval})}/>
        </div>
        <RemoveStoryRecord label="Remove weapon" uses={used} remove={()=>change(draft=>{
          delete draft.shooter!.weapons[id];
        })}/>
      </TaskDisclosure>
    </>}
  </fieldset>;
}
