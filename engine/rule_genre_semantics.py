"""Occurrence boundaries for the optional gameplay-provider contracts."""

GENRE_BOUNDARIES: dict[str, tuple[str, str]] = {
    "battle.started": (
        "The game opens an authored arena with fresh fighter state.",
        "Entering a room that contains an unused arena starts no battle.",
    ),
    "battle.won": (
        "The player wins an arena fight and returns to the adventure.",
        "Hitting the opponent leaves the fight active while the opponent has health.",
    ),
    "battle.lost": (
        "The player returns from an arena fight after defeat, a draw, or withdrawal.",
        "Guarding a hit keeps the fight active while both fighters have health.",
    ),
    "attack.started": (
        "The actor commits to the wind-up of a new attack.",
        "Holding an attack button through recovery does not start a second attack.",
    ),
    "attack.hit": (
        "An active attack resolves a hit against the target.",
        "Sweeping through an empty space resolves no hit.",
    ),
    "attack.missed": (
        "An attack's hit window closes without connecting.",
        "An unfinished swing can still connect before its window closes.",
    ),
    "attack.interrupted": (
        "Another effect interrupts an attack before its normal recovery finishes.",
        "Finishing the swing on schedule follows the normal recovery path.",
    ),
    "attack.recovered": (
        "The attacker finishes recovery and regains the actions recovery had restricted.",
        "A hit landing does not immediately end recovery.",
    ),
    "damage.attempted": (
        "A damage request reaches the target's mitigation checks.",
        "Previewing damage in a tooltip submits no request.",
    ),
    "damage.dealt": (
        "The source receives credit for damage actually applied to its target.",
        "A shield that absorbs the entire request can leave health unchanged.",
    ),
    "damage.received": (
        "The target commits a positive damage amount to its damageable state.",
        "Attack contact can occur while the target is invulnerable.",
    ),
    "damage.blocked": (
        "A guard or barrier blocks an incoming damage request.",
        "An attack that never reaches the target requires no block.",
    ),
    "damage.parried": (
        "The defender intercepts an incoming strike within the parry window.",
        "Guarding after the parry window can still produce an ordinary block.",
    ),
    "healing.received": (
        "The target recovers health through an accepted healing effect.",
        "A heal attempted at the health cap restores zero health.",
    ),
    "health.crossed": (
        "The target's health moves from one side of the configured health boundary to or across it.",
        "Further damage on the same side leaves the boundary uncrossed.",
    ),
    "shield.crossed": (
        "Shield charge crosses the configured boundary during absorption or recharge.",
        "Health loss while shield charge stays fixed produces no shield transition.",
    ),
    "actor.downed": (
        "The actor enters an incapacitated state from which revival is possible.",
        "Staggering an actor briefly leaves it able to continue fighting.",
    ),
    "actor.defeated": (
        "The combat system commits the actor's defeat outcome.",
        "A downed actor awaiting revival has not reached final defeat.",
    ),
    "actor.revived": (
        "The actor returns from a downed state to active play.",
        "Healing a standing ally does not revive it.",
    ),
    "status.applied": (
        "The target gains a status it did not already carry.",
        "Extending an existing instance only refreshes it.",
    ),
    "status.stacked": (
        "The target gains an additional stack of an existing status.",
        "Reapplication at the stack cap can refresh duration without adding a stack.",
    ),
    "status.refreshed": (
        "The duration of an existing status is renewed.",
        "Applying the status to an unaffected target creates a new instance.",
    ),
    "status.expired": (
        "An active status reaches the end of its own duration.",
        "A cleanse before expiry removes the status early.",
    ),
    "status.removed": (
        "A dispel, cleanse, or explicit command removes an active status.",
        "A resisted cleanse leaves the status active.",
    ),
    "ability.cast_started": (
        "The caster enters the cast phase for the accepted ability.",
        "An input rejected during cooldown never begins a cast.",
    ),
    "ability.cast_completed": (
        "The caster completes the cast and commits its configured effect.",
        "Releasing a charged ability before its completion point can cancel it.",
    ),
    "ability.cast_failed": (
        "The ability system resolves a cast attempt as unsuccessful.",
        "A pending cast still waiting for its target has no outcome.",
    ),
    "ability.cast_canceled": (
        "The caster or game explicitly cancels an in-progress cast.",
        "Insufficient resources detected before a cast begins is a failed attempt.",
    ),
    "weapon.equipped": (
        "The item becomes the weapon in an active equipment slot.",
        "Highlighting a weapon in the inventory leaves the active slot unchanged.",
    ),
    "weapon.unequipped": (
        "The weapon leaves its occupied equipment slot.",
        "Holstering an equipped item can preserve slot ownership.",
    ),
    "weapon.fired": (
        "The weapon accepts a discharge and commits the shot.",
        "Pressing fire during a lockout commits no shot.",
    ),
    "weapon.dry_fired": (
        "The weapon accepts a trigger pull with no ammunition available to discharge.",
        "Running out of ammo on the last successful shot is not a dry fire.",
    ),
    "reload.started": (
        "The weapon enters the reloading state.",
        "Opening an ammo box does not put the weapon into reload.",
    ),
    "reload.completed": (
        "The reload sequence finishes and commits its ammunition transfer.",
        "A reload animation interrupted before transfer leaves the reload incomplete.",
    ),
    "reload.interrupted": (
        "An in-progress reload stops early because another action interrupts it.",
        "Pressing reload with a full magazine never begins the interrupted sequence.",
    ),
    "ammunition.changed": (
        "A magazine or reserve commits a different round count.",
        "Inspecting the ammo count keeps its previous value.",
    ),
    "projectile.spawned": (
        "A projectile instance becomes active in the simulation.",
        "Spawning a muzzle flash creates no projectile.",
    ),
    "projectile.hit": (
        "A live projectile registers a collision accepted by its hit rules.",
        "Passing through a collider excluded by the hit mask registers no hit.",
    ),
    "projectile.pierced": (
        "A projectile penetrates a target and continues along its path.",
        "A hit that consumes the projectile cannot pierce onward.",
    ),
    "projectile.ricocheted": (
        "A qualifying surface reflects the projectile onto a new trajectory.",
        "Passing through a target preserves its trajectory.",
    ),
    "projectile.expired": (
        "The projectile reaches its lifetime or range limit.",
        "A projectile destroyed on impact can end before its lifetime expires.",
    ),
    "ai.target_acquired": (
        "An agent selects a target after previously having none.",
        "Maintaining pursuit of the same target does not reacquire it.",
    ),
    "ai.target_changed": (
        "An agent switches from one selected target to another.",
        "Seeing a second target without selecting it leaves targeting unchanged.",
    ),
    "ai.target_lost": (
        "The agent drops its current target and has no replacement.",
        "Switching directly to another visible enemy is a target change.",
    ),
    "ai.heard_noise": (
        "A sound stimulus reaches the agent and passes its hearing filters.",
        "A sound outside its hearing radius remains inaudible.",
    ),
    "sight.gained": (
        "The target passes the observer's visibility test after being unseen.",
        "Remaining in clear view does not repeatedly acquire sight.",
    ),
    "sight.lost": (
        "A previously seen target becomes occluded or leaves view.",
        "A target that was never visible cannot be lost from sight.",
    ),
    "suspicion.crossed": (
        "The agent's suspicion level moves across a configured threshold.",
        "Suspicion rising within the same band does not cross the threshold.",
    ),
    "alert.changed": (
        "The awareness state changes, such as from searching to alerted.",
        "The search timer advancing within the same state leaves alert unchanged.",
    ),
    "behavior.changed": (
        "The agent commits a transition to a different behavior.",
        "Another update of the existing behavior keeps that behavior active.",
    ),
    "patrol.reached": (
        "A patrolling agent enters the acceptance radius of its current waypoint.",
        "Passing near another waypoint out of sequence does not complete this leg.",
    ),
    "path.found": (
        "A navigation request returns a usable route to its requested destination.",
        "Submitting the request alone leaves the result pending.",
    ),
    "path.blocked": (
        "An obstruction invalidates progress on an already accepted route.",
        "A request that cannot find an initial route has no existing path to block.",
    ),
    "path.failed": (
        "A navigation request finishes without a usable route.",
        "Waiting for a pathfinding budget leaves the request pending.",
    ),
    "destination.reached": (
        "The agent satisfies the arrival test for its assigned destination.",
        "Crossing an intermediate waypoint still leaves the destination ahead.",
    ),
    "actor.stuck": (
        "The mobility monitor detects too little progress for the configured duration while movement is requested.",
        "An agent intentionally waiting at its destination is idle.",
    ),
    "actor.recovered": (
        "An actor previously marked stuck makes sufficient progress again.",
        "An unobstructed actor moving normally has no stuck state to clear.",
    ),
    "dash.started": (
        "The actor enters the accepted burst-movement phase of a dash.",
        "A dash input during cooldown leaves ordinary locomotion active.",
    ),
    "dash.ended": (
        "The actor exits an active dash through completion or early termination.",
        "Releasing a direction after the dash has ended adds no second end event.",
    ),
    "climb.started": (
        "The actor engages a climbable surface and begins climbing.",
        "Touching the surface while remaining grounded does not start climbing.",
    ),
    "climb.ended": (
        "The actor disengages from active climbing.",
        "Pausing on a wall while still attached preserves the climbing state.",
    ),
    "swim.started": (
        "The actor enters swimming locomotion in a qualifying liquid.",
        "Standing ankle-deep in water can leave walking active.",
    ),
    "swim.ended": (
        "The actor leaves swimming locomotion.",
        "Surfacing for air while still swimming preserves the swim state.",
    ),
    "glide.started": (
        "The actor engages gliding flight.",
        "Simply falling after a jump does not deploy the glider.",
    ),
    "glide.ended": (
        "The actor exits gliding flight by landing or disengaging.",
        "A gust changing glide speed keeps the glide active.",
    ),
    "ladder.mounted": (
        "The actor attaches to a ladder and begins ladder locomotion.",
        "Overlapping the ladder trigger alone need not attach the actor.",
    ),
    "ladder.dismounted": (
        "The actor leaves its attached ladder.",
        "Stopping midway while holding the ladder preserves attachment.",
    ),
    "grapple.attached": (
        "The grapple establishes a tether to a valid anchor.",
        "A hook flying toward its anchor has no tether yet.",
    ),
    "grapple.released": (
        "An active grapple tether is detached.",
        "Retracting a missed hook removes no tether.",
    ),
    "body.slept": (
        "The physics solver transitions an active body into sleep.",
        "A briefly stationary body may still be awake.",
    ),
    "body.woke": (
        "The solver activates a sleeping body after contact, force, or an explicit wake.",
        "Applying force to an already awake body leaves its sleep state unchanged.",
    ),
    "object.pushed": (
        "A push action displaces the pushable object.",
        "Pushing against a blocked object that does not move registers no displacement.",
    ),
    "object.carried": (
        "A carrier takes control of the object as carried cargo.",
        "Brushing a loose object leaves it in the world.",
    ),
    "object.dropped": (
        "The carrier releases the object without an intentional throwing impulse.",
        "Placing it in another inventory can preserve carried ownership.",
    ),
    "object.thrown": (
        "The carrier releases the object with a throwing impulse.",
        "Letting it fall under gravity is a drop.",
    ),
    "object.broken": (
        "The object reaches its break condition and changes to its broken state.",
        "Taking damage while still intact leaves it unbroken.",
    ),
    "object.crushed": (
        "Compression between obstacles satisfies the object's crushing condition.",
        "Merely resting against a wall applies no qualifying compression.",
    ),
    "item.examined": (
        "The player invokes the item's examination interaction.",
        "Highlighting an inventory slot only selects the item.",
    ),
    "item.combined": (
        "A valid combination consumes or transforms its input items and commits the result.",
        "Placing incompatible items together yields no combination.",
    ),
    "conversation.started": (
        "A dialogue session opens with a participant.",
        "Walking into talking range only makes conversation possible.",
    ),
    "conversation.ended": (
        "The active dialogue session closes.",
        "Advancing to the next speech line keeps the conversation open.",
    ),
    "dialogue.shown": (
        "The dialogue system presents a new line or node to the player.",
        "A redraw of the same line adds no new presentation.",
    ),
    "dialogue.advanced": (
        "The session accepts an advance and moves beyond its current line.",
        "Revealing the rest of the current line leaves the node unchanged.",
    ),
    "choice.offered": (
        "The conversation presents a decision with selectable options.",
        "A straight dialogue line offers no choice.",
    ),
    "choice.selected": (
        "The player commits one of the offered options.",
        "Moving the highlight among options leaves the choice pending.",
    ),
    "quest.accepted": (
        "The player or game adds the offered quest to active quests.",
        "Reading its description leaves acceptance pending.",
    ),
    "quest.advanced": (
        "An active quest commits progress on a tracked step.",
        "Repeating an already credited requirement adds no progress.",
    ),
    "quest.completed": (
        "The quest reaches its successful completion state.",
        "Meeting one requirement can leave other required steps unfinished.",
    ),
    "quest.failed": (
        "The quest commits a failure outcome.",
        "A temporary setback can leave the quest active.",
    ),
    "quest.abandoned": (
        "The active quest is deliberately given up.",
        "A timer expiring can fail the quest without player abandonment.",
    ),
    "quest.rewarded": (
        "The quest reward is actually granted or claimed.",
        "Completing a quest with a reward awaiting collection has not granted it.",
    ),
    "cutscene.started": (
        "The game begins playback of the cutscene.",
        "Preloading its assets leaves playback idle.",
    ),
    "cutscene.skipped": (
        "An accepted skip command ends or jumps past active cutscene playback.",
        "Opening a skip confirmation leaves playback unresolved.",
    ),
    "cutscene.finished": (
        "Cutscene playback reaches its natural end.",
        "An accepted skip exits before natural completion.",
    ),
    "piece.selected": (
        "A piece becomes the active board selection.",
        "Hovering over a piece leaves selection unchanged.",
    ),
    "piece.placed": (
        "A legal placement commits a piece to a board cell.",
        "A placement preview does not occupy the cell.",
    ),
    "piece.moved": (
        "An existing piece commits a legal board position change.",
        "Dragging a ghost to an invalid square leaves the piece in place.",
    ),
    "piece.rotated": (
        "The board commits a different orientation for the piece.",
        "Previewing rotation without committing leaves its orientation unchanged.",
    ),
    "piece.matched": (
        "The match resolver accepts a qualifying group containing the piece.",
        "Adjacent pieces below the match size remain unmatched.",
    ),
    "piece.removed": (
        "The solver removes the piece from its occupied cell.",
        "Marking it for a future removal leaves it on the board.",
    ),
    "move.rejected": (
        "The board explicitly rejects a submitted move under its rules.",
        "A player hovering over an illegal move has submitted nothing.",
    ),
    "sequence.advanced": (
        "A valid next input advances the current puzzle sequence.",
        "Repeating the previous input need not satisfy the next step.",
    ),
    "sequence.broken": (
        "An incorrect input or timeout breaks a sequence already in progress.",
        "Waiting before the sequence starts has no active streak to break.",
    ),
    "sequence.completed": (
        "The final required step completes the configured sequence.",
        "A correct prefix leaves additional steps outstanding.",
    ),
    "puzzle.solved": (
        "The puzzle evaluates its success condition as satisfied for the first time.",
        "Completing one subgoal need not solve the whole puzzle.",
    ),
    "puzzle.reset": (
        "The puzzle restores its initial board or sequence state.",
        "Undoing a single move can leave the puzzle partly progressed.",
    ),
    "moves.exhausted": (
        "The remaining move allowance transitions to zero.",
        "Taking the penultimate move leaves a move available.",
    ),
    "round.started": (
        "The match begins a new numbered round.",
        "Starting the next player's turn within a round preserves that round.",
    ),
    "round.ended": (
        "The round's completion condition resolves and the round closes.",
        "Ending an intermediate turn leaves the round open.",
    ),
    "turn.started": (
        "Control passes to the active participant for a new turn.",
        "Selecting another unit during the same turn preserves turn ownership.",
    ),
    "turn.ended": (
        "The current participant commits or is forced to end the active turn.",
        "Finishing one action can leave additional actions available.",
    ),
    "phase.started": (
        "The turn or round enters its next named phase.",
        "Another update within the same phase leaves the phase active.",
    ),
    "phase.ended": (
        "The current phase closes and its remaining actions expire.",
        "Completing a card animation inside the phase leaves it open.",
    ),
    "action_points.changed": (
        "A unit's spendable action-point count changes.",
        "Previewing an action cost spends no points.",
    ),
    "action_points.exhausted": (
        "The unit's available action points drop to zero.",
        "A rejected expensive action preserves its positive balance.",
    ),
    "card.drawn": (
        "A draw transfers a card from the draw pile to the hand.",
        "Revealing the top card keeps it in the pile.",
    ),
    "card.played": (
        "A legal card play commits the card from the hand to resolution.",
        "Dragging a card onto an invalid target leaves it in hand.",
    ),
    "card.discarded": (
        "The card enters the discard pile.",
        "Exhausting a card can move it to a separate zone.",
    ),
    "card.exhausted": (
        "The card enters the exhausted zone under the game's reuse rules.",
        "Discarding a recyclable card leaves it available for reshuffle.",
    ),
    "deck.shuffled": (
        "The card system commits a shuffle of the designated pile.",
        "Viewing cards in a sorted UI can leave the draw order untouched.",
    ),
    "deck.depleted": (
        "The draw pile changes from containing cards to empty.",
        "Attempting to draw again from an already empty pile adds no depletion.",
    ),
    "unit.selected": (
        "A unit becomes the current tactical selection.",
        "Hovering a tile near the unit leaves selection unchanged.",
    ),
    "unit.moved": (
        "The unit completes an accepted tactical move to a new position.",
        "Plotting a path spends no movement and changes no position.",
    ),
    "unit.committed": (
        "The player confirms the unit's command or deployment.",
        "Previewing a command leaves the unit uncommitted.",
    ),
    "encounter.triggered": (
        "The game activates an encounter after its trigger criteria are met.",
        "Entering the area before its prerequisites are met leaves it dormant.",
    ),
    "encounter.cleared": (
        "All configured encounter victory conditions are satisfied.",
        "Defeating one enemy can leave another objective active.",
    ),
    "encounter.failed": (
        "The encounter resolves with its defined loss condition.",
        "Losing health while a recovery path remains keeps the encounter open.",
    ),
    "wave.started": (
        "The encounter begins the next scheduled wave.",
        "Displaying the countdown does not start spawning the wave.",
    ),
    "wave.cleared": (
        "The wave has finished spawning and all required threats are resolved.",
        "An empty arena between scheduled spawns leaves the wave active.",
    ),
    "spawn_group.exhausted": (
        "The group issues its final allowed spawn and has no remaining spawn budget.",
        "Killing the current batch does not consume unused spawns.",
    ),
    "enemy.reached_exit": (
        "A live enemy reaches and is accepted by the defended exit.",
        "Destroying it just outside the exit prevents arrival.",
    ),
    "base.health_changed": (
        "A committed damage or repair changes the defended base's health.",
        "An attack absorbed before health damage leaves base health unchanged.",
    ),
    "boss.phase_changed": (
        "The boss transitions to a different named encounter phase.",
        "Repeating an attack pattern within a phase preserves its phase.",
    ),
    "reward.offered": (
        "A reward selection or claimable reward becomes available.",
        "Calculating a possible drop has not offered it to the player.",
    ),
    "reward.claimed": (
        "The player or game commits receipt of an offered reward.",
        "Selecting a preview leaves the reward available to claim.",
    ),
    "currency.changed": (
        "A committed ledger transaction changes the balance of a currency.",
        "Viewing a price quote leaves the balance unchanged.",
    ),
    "purchase.requested": (
        "The buyer submits an order for transaction validation.",
        "Browsing merchandise sends no purchase request.",
    ),
    "purchase.completed": (
        "Payment and the purchased good or service are committed successfully.",
        "A pending authorization leaves the purchase unresolved.",
    ),
    "purchase.denied": (
        "The shop rejects a submitted order and reports the rejection.",
        "Backing out of the shop before submitting is no denial.",
    ),
    "sale.requested": (
        "The seller submits an offer to sell the item or quantity.",
        "Highlighting the item for a price quote submits no sale.",
    ),
    "sale.completed": (
        "The item transfer and sale proceeds commit successfully.",
        "A valuation or offer alone changes no ownership.",
    ),
    "sale.denied": (
        "A submitted sale is rejected by the buyer or trading rules.",
        "Withdrawing the offer before submission produces no rejection.",
    ),
    "recipe.discovered": (
        "The recipe is newly added to the player's known recipes.",
        "Opening an already known recipe leaves discovery unchanged.",
    ),
    "crafting.started": (
        "A valid recipe job enters active crafting.",
        "Previewing ingredients or queuing an unavailable recipe starts no job.",
    ),
    "crafting.completed": (
        "The craft job commits its intended output.",
        "A full progress bar awaiting completion validation has no committed output.",
    ),
    "crafting.failed": (
        "A craft job resolves with a failure outcome.",
        "Pausing the job for missing fuel keeps it pending.",
    ),
    "crafting.canceled": (
        "An active or queued craft job is explicitly canceled.",
        "A recipe failure can end a job without a cancellation.",
    ),
    "building.placed": (
        "The game commits a valid building footprint to the world.",
        "A ghost blueprint hovering over a site occupies no footprint.",
    ),
    "building.upgraded": (
        "A completed upgrade changes the building's tier or installed features.",
        "Paying for an upgrade in progress leaves the current tier in place.",
    ),
    "building.damaged": (
        "A damage transaction reduces the building's condition.",
        "A blocked projectile leaves the structure's condition intact.",
    ),
    "building.repaired": (
        "A repair restores some lost building condition.",
        "Using repair tools on a fully repaired building adds no condition.",
    ),
    "building.removed": (
        "The building is removed from the active build grid or world.",
        "Temporarily disabling production preserves the building.",
    ),
    "resource.gathered": (
        "Harvesting commits a yield from the resource node.",
        "Striking a node without earning a yield gathers nothing.",
    ),
    "resource.depleted": (
        "The resource node's remaining supply falls to zero.",
        "A successful harvest can leave more material in the node.",
    ),
    "crop.planted": (
        "A valid planting action establishes a crop in the plot.",
        "Selecting a seed in the toolbar leaves the plot empty.",
    ),
    "crop.watered": (
        "Watering successfully changes the crop or plot's irrigation state.",
        "A watering attempt outside the plot leaves it dry.",
    ),
    "crop.matured": (
        "A growing crop reaches its harvestable stage.",
        "Advancing an earlier growth stage leaves the crop unripe.",
    ),
    "crop.harvested": (
        "A harvest action commits the mature crop's yield.",
        "Becoming mature only makes harvesting possible.",
    ),
    "day.changed": (
        "The simulation clock crosses into a different game day.",
        "An hour ticking forward within the day preserves the date.",
    ),
    "season.changed": (
        "The world calendar enters a different season.",
        "A cold day within the same season is just weather.",
    ),
    "weather.changed": (
        "The weather system commits a change of weather state.",
        "A forecast announces possible future weather without changing the present.",
    ),
    "hunger.crossed": (
        "The hunger meter crosses a configured threshold in either direction.",
        "A hunger change within the same range leaves the threshold uncrossed.",
    ),
    "stamina.crossed": (
        "The stamina meter crosses its configured threshold through spending or recovery.",
        "Holding a steady stamina value at the boundary adds no crossing.",
    ),
    "temperature.crossed": (
        "The tracked temperature passes its configured hot or cold boundary.",
        "A fluctuation on the same side of the boundary registers no crossing.",
    ),
    "area.discovered": (
        "The exploration ledger records a previously undiscovered area for the player.",
        "Revisiting a known area preserves the discovery ledger.",
    ),
    "countdown.started": (
        "The competition starts its pre-event countdown.",
        "Waiting in the lobby before the clock starts leaves the countdown idle.",
    ),
    "countdown.finished": (
        "An active countdown reaches its terminal count.",
        "Canceling the countdown before zero ends it without completion.",
    ),
    "lap.completed": (
        "The racer crosses the lap line after satisfying the required checkpoint order.",
        "Crossing the line after skipping a required sector earns no lap.",
    ),
    "sector.completed": (
        "The racer completes the required timing sector in order.",
        "Driving through an unrelated timing gate leaves this sector pending.",
    ),
    "wrong_way.entered": (
        "The racer begins meeting the course's wrong-way condition.",
        "Briefly drifting sideways need not satisfy its direction test.",
    ),
    "wrong_way.cleared": (
        "A racer previously marked wrong-way returns to the permitted direction.",
        "Following the course normally adds no clearing transition.",
    ),
    "finish.crossed": (
        "The competitor crosses the valid finish boundary under the race's eligibility rules.",
        "A mid-race crossing can count only as a lap.",
    ),
    "possession.changed": (
        "Game control of the ball or objective transfers to a different owner.",
        "A touch that leaves possession with the same team preserves ownership.",
    ),
    "sports.goal_scored": (
        "The scoring system accepts a legal goal and credits the scorer or team.",
        "A disallowed goal leaves the official score unchanged.",
    ),
    "beat.reached": (
        "The transport crosses the next beat boundary in the active beat map.",
        "Rendering several frames during one beat adds no extra beat.",
    ),
    "bar.reached": (
        "The transport crosses the downbeat of a new musical bar.",
        "An intermediate beat stays within the current bar.",
    ),
    "note.hit": (
        "The input is accepted within the note's scoring window.",
        "An input outside the timing window earns no hit.",
    ),
    "note.held": (
        "A sustain note satisfies the required hold interval while input remains active.",
        "Tapping and releasing before the sustain interval earns no hold.",
    ),
    "note.released": (
        "The player releases an active sustained note and the rhythm system scores its release.",
        "Releasing a button without an active sustain ends no note.",
    ),
    "note.missed": (
        "A note's scoring window closes without an accepted input.",
        "A note still inside its scoring window can still be hit.",
    ),
    "combo.changed": (
        "The competition commits a different combo count after a hit, miss, or reset.",
        "Displaying the current combo adds no count.",
    ),
}
