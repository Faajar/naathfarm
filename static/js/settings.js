/**
 * Game Settings schema, presets, per-folder overrides, live hot-reload, and Owner Scripts Studio.
 */

import { store, hooks } from "./state.js";
import { api, copyTextToClipboard, showToast } from "./api.js";
import { escHtml } from "./format.js";
import { setTxt } from "./components.js";

export const GS_PRESETS = {
  none: {
    label: "No Preset / Script (AFK Only)",
    features: {
      autoStory: false, autoHardNightmare: false, autoSummon: false, autoFreeSummon: false, smartBannerSniper: false,
      autoBestTeam: false, autoLevelTeam: false, autoGear: false, autoUpgradeGear: false, autoLimitBreakGear: false,
      autoReforgeGear: false, autoUnequipAboveCap: false, autoAwaken: false, autoCrest: false, autoSalvage: false,
      smartSalvageLegend: false, autoPets: false, autoHatchEggs: false, autoFusePets: false, autoSellCommonPets: false,
      smartSellLegendPets: false, keepShinyPets: true, autoClaim: false, autoMissions: false, autoDaily: false,
      autoOfflineClaim: false, autoWorldBoss: false, autoOpenWbBags: false, autoRaid: false, raidAutoRepeat: false,
      autoBossRush: false, autoElementalRush: false, autoArena: false, autoGuild: false, autoGuildBoss: false,
      autoGuildDonate: false, autoTavern: false, tavernFreeReroll: false, autoRamen: false, autoBondFocus: false,
      auto2xSpeed: false, keepAutoUltsOn: false, autoWaveStallReset: false, autoRedeemBuiltinCodes: false,
      fightSecretBoss: false, useSecretDivine: false, keepSummonedSecretInBag: true, autoAuctionList: false,
      autoAuctionClaimMail: false, auctionSpamWhenFull: false, auctionSkipUpgradedGear: true, auctionSkipShinyPets: true,
    },
    options: {
      mode: "No Script (AFK Only)",
    },
    tuning: {},
  },
  kaitun: {
    label: "Kaitun v1 (Combo Sniper)",
    features: {
      autoStory: true, autoHardNightmare: true, autoSummon: true, autoFreeSummon: true, smartBannerSniper: true,
      autoBestTeam: true, autoLevelTeam: true, autoAwaken: true, autoBondFocus: true,
      autoGear: true, autoUnequipAboveCap: true, autoUpgradeGear: true, autoLimitBreakGear: true,
      autoReforgeGear: true, autoCrest: true, autoSalvage: true, smartSalvageLegend: true,
      autoPets: true, autoHatchEggs: false, autoFusePets: true, autoSellCommonPets: true, smartSellLegendPets: true, keepShinyPets: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoWorldBoss: true, autoOpenWbBags: false, autoRaid: true, raidAutoRepeat: true,
      autoBossRush: true, autoElementalRush: false, autoArena: true,
      autoGuild: true, autoGuildBoss: true, autoTavern: true, autoRamen: true,
      auto2xSpeed: true, keepAutoUltsOn: true, autoWaveStallReset: true,
      autoRedeemBuiltinCodes: true, useSecretDivine: false, fightSecretBoss: false,
    },
    options: {
      mode: "Kaitun v1 (Combo Sniper)",
      storyDifficulty: "Auto Highest",
      storyTargetMode: "Push Next Stage",
      raidBosses: "Siege Golem, Twin Devils, Skeleton Knight, Arsenal Horror",
      raidDifficulty: "Auto Highest",
      raidPartyMode: "Solo",
      arenaTarget: "Lowest Power",
      summonBanner: "standard",
      summonTier: "normal",
      summonSize: "x50",
      targetMythicCombo: "brothers_nazarick",
      heroMaxEquipRarity: "Max Mythic (Keep Secret/Divine Free)",
      gearMaxEquipRarity: "Max Legendary (Keep Mythic+ Free)",
      gearUpgradeMinRarity: "Epic+",
      salvageUpTo: "Epic",
      crestMinTier: "Legendary+",
      equipPet: "Max Mythic (Keep Divine Free)",
      sellPetsUpTo: "Epic",
      ramenPreferredMeal: "Auto Best",
    },
    tuning: {
      waveResetAt: 0,
      summonUntilPower: 95000,
      gemsToKeep: 0,
      maxGearLevel: 10,
      maxGearStars: 5,
      oreToKeep: 5000,
      crestTokensToKeep: 0,
    },
  },
  kaitun_v2: {
    label: "Kaitun v2 (Fast Power + Raid)",
    features: {
      autoStory: true, autoHardNightmare: false, autoSummon: true, autoFreeSummon: true, smartBannerSniper: false,
      autoBestTeam: true, autoLevelTeam: true, autoAwaken: true, autoBondFocus: true,
      autoGear: true, autoUnequipAboveCap: true, autoUpgradeGear: true, autoLimitBreakGear: true,
      autoReforgeGear: true, autoCrest: true, autoSalvage: true, smartSalvageLegend: true,
      autoPets: true, autoHatchEggs: true, autoFusePets: true, autoSellCommonPets: true, smartSellLegendPets: true, keepShinyPets: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoWorldBoss: true, autoOpenWbBags: true, autoRaid: true, raidAutoRepeat: true,
      autoBossRush: false, autoElementalRush: false, autoArena: false,
      autoGuild: true, autoGuildBoss: false, autoTavern: true, autoRamen: true,
      auto2xSpeed: true, keepAutoUltsOn: true, autoWaveStallReset: true,
      autoRedeemBuiltinCodes: true, useSecretDivine: false, keepSummonedSecretInBag: true, fightSecretBoss: false,
    },
    options: {
      mode: "Kaitun v2 (Fast Power)",
      storyDifficulty: "Normal",
      storyTargetMode: "Push Next Stage",
      raidBosses: "Siege Golem",
      raidDifficulty: "Auto Highest",
      raidPartyMode: "Solo",
      arenaTarget: "Lowest Power",
      summonBanner: "queenshounds",
      summonTier: "normal",
      summonSize: "x10",
      targetMythicCombo: "dark_light_any",
      heroMaxEquipRarity: "Max Mythic (Keep Secret/Divine Free)",
      gearMaxEquipRarity: "Max Legendary (Keep Mythic+ Free)",
      gearUpgradeMinRarity: "Epic+",
      reforgeTargetGrade: "A",
      salvageUpTo: "Epic",
      crestMinTier: "Legendary+",
      equipPet: "Max Mythic (Keep Divine Free)",
      hatchEggType: "Both",
      sellPetsUpTo: "Epic",
      ramenPreferredMeal: "Auto Best",
    },
    tuning: {
      waveResetAt: 0,
      summonUntilPower: 0,
      gemsToKeep: 0,
      maxGearLevel: 10,
      maxGearStars: 5,
      oreToKeep: 5000,
      crestTokensToKeep: 0,
    },
  },
  endgame_farm: {
    label: "Endgame Farm (Secret Team · Keep Summon Secret)",
    features: {
      autoStory: true, autoHardNightmare: false, autoSummon: false, autoFreeSummon: true, smartBannerSniper: true,
      autoBestTeam: true, autoLevelTeam: true, autoAwaken: true, autoBondFocus: true,
      autoGear: true, autoUnequipAboveCap: false, autoUpgradeGear: true, autoLimitBreakGear: true,
      autoReforgeGear: true, autoCrest: true, autoSalvage: true, smartSalvageLegend: true,
      autoPets: true, autoHatchEggs: true, autoFusePets: true, autoSellCommonPets: true, smartSellLegendPets: true, keepShinyPets: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoWorldBoss: true, autoOpenWbBags: true, autoRaid: true, raidAutoRepeat: true,
      autoBossRush: false, autoElementalRush: false, autoArena: false,
      autoGuild: true, autoGuildBoss: false, autoTavern: true, autoRamen: true,
      auto2xSpeed: true, keepAutoUltsOn: true, autoWaveStallReset: true,
      autoRedeemBuiltinCodes: true, useSecretDivine: true, keepSummonedSecretInBag: true, fightSecretBoss: false,
    },
    options: {
      mode: "Endgame Farm",
      storyDifficulty: "Normal",
      storyTargetMode: "Push Next Stage",
      raidBosses: "Siege Golem",
      raidDifficulty: "Auto Highest",
      raidPartyMode: "Solo",
      arenaTarget: "Lowest Power",
      summonBanner: "standard",
      summonTier: "normal",
      summonSize: "x50",
      targetMythicCombo: "dark_light_any",
      heroMaxEquipRarity: "Any (All Rarities)",
      gearMaxEquipRarity: "Max Mythic (Keep Secret/Divine Free)",
      gearUpgradeMinRarity: "Epic+",
      reforgeTargetGrade: "A",
      salvageUpTo: "Epic",
      crestMinTier: "Legendary+",
      equipPet: "Max Mythic (Keep Divine Free)",
      hatchEggType: "Both",
      sellPetsUpTo: "Epic",
      ramenPreferredMeal: "Auto Best",
    },
    tuning: {
      waveResetAt: 0,
      summonUntilPower: 0,
      gemsToKeep: 0,
      maxGearLevel: 10,
      maxGearStars: 5,
      oreToKeep: 5000,
      crestTokensToKeep: 0,
    },
  },
  fast_gems: {
    label: "Fast Gems (Raid + WB Meta)",
    features: {
      autoRaid: true, raidAutoRepeat: true, autoWorldBoss: true, autoOpenWbBags: true,
      autoBossRush: true, autoElementalRush: false, autoArena: true, autoStory: true,
      autoHardNightmare: true, autoGuild: true, autoGuildBoss: true, autoTavern: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoRamen: true, auto2xSpeed: true, keepAutoUltsOn: true, autoSummon: true,
      autoFreeSummon: true, autoWaveStallReset: true,
    },
    options: {
      mode: "Fast Gems", raidDifficulty: "Auto Highest", raidPartyMode: "Solo",
      storyDifficulty: "Auto Highest", storyTargetMode: "Push Next Stage",
      arenaTarget: "Lowest Power", ramenPreferredMeal: "Auto Best",
      summonBanner: "standard", summonTier: "normal", summonSize: "x50",
    },
    tuning: { waveResetAt: 0, summonUntilPower: 87500, gemsToKeep: 0, raidIntervalSec: 15 },
  },
  fast_level: {
    label: "Fast Level (Infinity)",
    features: {
      autoStory: false, autoRaid: false, autoWorldBoss: false, autoBossRush: false,
      autoElementalRush: false, autoArena: false, auto2xSpeed: true, keepAutoUltsOn: true,
      autoWaveStallReset: true, autoLevelTeam: true, autoBestTeam: true, autoRamen: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoTavern: true, autoGuild: true, autoGuildBoss: false,
    },
    options: {
      mode: "Fast Level (Infinity)", ramenPreferredMeal: "Auto Best",
    },
    tuning: { waveResetAt: 0 },
  },
  trade_farmer: {
    label: "Trade Farmer (Max Legend Gear)",
    features: {
      autoStory: true, autoHardNightmare: true, autoWorldBoss: true, autoOpenWbBags: false,
      autoRaid: true, raidAutoRepeat: true, autoBossRush: true, autoElementalRush: false,
      autoArena: true, autoClaim: true, autoMissions: true, autoDaily: true,
      autoOfflineClaim: true, autoGuild: true, autoGuildBoss: true, autoTavern: true,
      autoRamen: true, auto2xSpeed: true, keepAutoUltsOn: true, autoGear: true,
      autoUnequipAboveCap: true, autoUpgradeGear: true, autoSalvage: true, autoPets: true,
      autoHatchEggs: false, autoFusePets: true, autoSellCommonPets: true, smartSellLegendPets: true, keepShinyPets: true, useSecretDivine: false,
      autoSummon: true, autoFreeSummon: true,
    },
    options: {
      mode: "Fast Gems",
      raidDifficulty: "Auto Highest",
      summonBanner: "standard",
      summonTier: "normal",
      summonSize: "x50",
      heroMaxEquipRarity: "Max Mythic (Keep Secret/Divine Free)",
      gearMaxEquipRarity: "Max Legendary (Keep Mythic+ Free)",
      gearUpgradeMinRarity: "Legendary+",
      salvageUpTo: "Epic",
      equipPet: "Max Mythic (Keep Divine Free)",
      sellPetsUpTo: "Epic",
    },
    tuning: { waveResetAt: 0, maxGearLevel: 10, summonUntilPower: 87500 },
  },
  balanced: {
    label: "Balanced Full Farm",
    features: {
      autoStory: true, autoHardNightmare: true, autoSummon: true, autoFreeSummon: true, smartBannerSniper: true,
      autoBestTeam: true, autoLevelTeam: true, autoGear: true, autoUpgradeGear: true,
      autoUnequipAboveCap: true, autoAwaken: true, autoCrest: true, autoSalvage: true,
      autoPets: true, autoFusePets: true, autoSellCommonPets: true, keepShinyPets: true,
      autoClaim: true, autoMissions: true, autoDaily: true, autoOfflineClaim: true,
      autoWorldBoss: true, autoOpenWbBags: true, autoRaid: true, raidAutoRepeat: true,
      autoBossRush: true, autoElementalRush: true, autoArena: true, autoGuild: true,
      autoGuildBoss: true, autoTavern: true, autoRamen: true, autoBondFocus: true,
      auto2xSpeed: true, keepAutoUltsOn: true, autoWaveStallReset: true,
    },
    options: {
      mode: "Auto Balanced",
      summonBanner: "standard",
      summonTier: "normal",
      summonSize: "x50",
      heroMaxEquipRarity: "Any (All Rarities)",
      gearMaxEquipRarity: "Any (All Rarities)",
      gearUpgradeMinRarity: "Legendary+",
      equipPet: "Best",
    },
    tuning: { waveResetAt: 0 },
  },
};

export function applyGsPreset(key) {
  const p = GS_PRESETS[key];
  if (!p) return;
  if (!store.gsDraft) store.gsDraft = JSON.parse(JSON.stringify(store.state?.game_settings || { features: {}, options: {}, tuning: {} }));
  store.gsDraft.features = { ...(store.gsDraft.features || {}), ...(p.features || {}) };
  store.gsDraft.options = { ...(store.gsDraft.options || {}), ...(p.options || {}) };
  store.gsDraft.tuning = { ...(store.gsDraft.tuning || {}), ...(p.tuning || {}) };
  renderGameSettings();
  showToast(`Loaded '${p.label}' preset — click Save to apply.`);
}

export const GS_SCHEMA = {
  general: [
    { kind: "header", title: "Combat & Mode" },
    {
      sec: "options", key: "mode", type: "select", title: "Farm Mode",
      desc: "Primary loop priority for active accounts.",
      choices: ["No Script (AFK Only)", "Kaitun v1 (Combo Sniper)", "Kaitun v2 (Fast Power)", "Endgame Farm", "Fast Gems", "Fast Level (Infinity)", "Auto Balanced", "Story Push", "Infinite Wave", "Raid Focus", "Events & Rush", "Secret Hunt"],
    },
    { sec: "features", key: "auto2xSpeed", type: "toggle", title: "2x Battle Speed", desc: "Keep 2x combat speed enabled." },
    { sec: "features", key: "keepAutoUltsOn", type: "toggle", title: "Auto Ultimates", desc: "Trigger ultimates automatically in fights." },
    { sec: "features", key: "autoWaveStallReset", type: "toggle", title: "Wave Stall Reset", desc: "Reset wave if stuck over 90s on a boss." },
    { sec: "features", key: "fightSecretBoss", type: "toggle", title: "Fight Secret Boss", desc: "Accept and fight Secret Boss spawns." },
    { sec: "tuning", key: "waveResetAt", type: "number", title: "Wave Reset Cap", desc: "0 auto-tunes to ~65% of Best Wave.", min: 0, max: 99999, step: 5 },
    { kind: "header", title: "Codes & Pacing" },
    { sec: "features", key: "autoRedeemBuiltinCodes", type: "toggle", title: "Auto-Redeem Codes", desc: "Redeem active milestone codes at Lv 30–55." },
    { sec: "options", key: "redeemCodes", type: "text", title: "Custom Codes", desc: "Comma-separated, optional level gate (CODE:25)." },
    { sec: "tuning", key: "actionDelaySec", type: "number", title: "Action Delay (s)", desc: "Interval between background maintenance cycles.", min: 0.5, max: 30, step: 0.1 },
  ],
  story: [
    { kind: "header", title: "Story Progression" },
    { sec: "features", key: "autoStory", type: "toggle", title: "Auto Story", desc: "Run and advance through Story stages." },
    {
      sec: "options", key: "storyDifficulty", type: "select", title: "Difficulty",
      desc: "Lock a tier or auto-advance up to Abyss.",
      choices: ["Auto Highest", "Normal", "Hard", "Nightmare", "Abyss"],
    },
    {
      sec: "options", key: "storyTargetMode", type: "select", title: "Stage Target",
      desc: "Push new stages or repeat a cleared one.",
      choices: ["Push Next Stage", "Repeat Highest Cleared", "Repeat Specific Stage"],
    },
    { sec: "tuning", key: "storyTargetStage", type: "number", title: "Specific Stage (1–65)", desc: "Stage index when repeating a specific stage.", min: 1, max: 65, step: 1 },
    { sec: "features", key: "autoHardNightmare", type: "toggle", title: "Push Higher Tiers", desc: "Continue into Hard, Nightmare, and Abyss after Normal." },
  ],
  raid: [
    { kind: "header", title: "Raid Configuration" },
    { sec: "features", key: "autoRaid", type: "toggle", title: "Auto Raid", desc: "Enter and clear selected Raid bosses." },
    {
      sec: "options", key: "raidBosses", type: "multichip", title: "Target Bosses",
      desc: "Click bosses to include in the raid rotation.",
      chips: [
        { val: "Arsenal Horror", tag: "Gun Devil" },
        { val: "Siege Golem", tag: "Golem" },
        { val: "Twin Devils", tag: "Twin" },
        { val: "Flame Devil", tag: "Flame" },
        { val: "Frost Devil", tag: "Frost" },
        { val: "Skeleton Knight", tag: "Skull" },
        { val: "Void", tag: "Void" },
        { val: "Golden Sky Emperor", tag: "Limited" },
      ],
    },
    {
      sec: "options", key: "raidDifficulty", type: "select", title: "Difficulty",
      desc: "Auto Highest scales with team power and steps down on loss.",
      choices: ["Auto Highest", "Normal", "Nightmare", "Abyss"],
    },
    {
      sec: "options", key: "raidPartyMode", type: "select", title: "Party Mode",
      desc: "Solo lobbies or join matching open parties.",
      choices: ["Solo", "Join Open Party (Fallback Solo)", "Join Open Party Only"],
    },
    { sec: "features", key: "raidAutoRepeat", type: "toggle", title: "Auto Repeat", desc: "Keep in-game auto repeat enabled in raid lobbies." },
    { sec: "tuning", key: "raidIntervalSec", type: "number", title: "Check Interval (s)", desc: "Raid check cadence in Auto Balanced mode.", min: 15, max: 600, step: 5 },
  ],
  events: [
    { kind: "header", title: "World Boss & Rush" },
    { sec: "features", key: "autoWorldBoss", type: "toggle", title: "Auto World Boss", desc: "Join World Boss spawns immediately." },
    { sec: "features", key: "autoOpenWbBags", type: "toggle", title: "Open WB Bags", desc: "Open World Boss reward bags automatically." },
    { sec: "features", key: "autoBossRush", type: "toggle", title: "Auto Boss Rush", desc: "Run Tailed Beast Rush whenever cooldown is ready." },
    { sec: "tuning", key: "bossRushStopAt", type: "number", title: "Boss Rush Stop Floor", desc: "Cash out at this floor (0 = max).", min: 0, max: 50, step: 1 },
    { sec: "features", key: "autoElementalRush", type: "toggle", title: "Auto Elemental Rush", desc: "Spend Elemental Keys on selected bosses." },
    {
      sec: "options", key: "elemRushBosses", type: "multichip", title: "Elemental Rush Bosses",
      desc: "Bosses to rotate through when keys are available.",
      chips: [
        { val: "Puck", tag: "er_puck" },
        { val: "Guanyin", tag: "er_guanyin" },
        { val: "Ifrit", tag: "er_ifrit" },
        { val: "Adam", tag: "er_adam" },
        { val: "Statue of God", tag: "er_statue" },
      ],
    },
    { sec: "tuning", key: "elemKeysToKeep", type: "number", title: "Keys Reserve", desc: "Stop Elemental Rush at this key reserve.", min: 0, max: 999, step: 1 },
    { kind: "header", title: "Arena" },
    { sec: "features", key: "autoArena", type: "toggle", title: "Auto Arena", desc: "Use daily Arena attempts periodically." },
    {
      sec: "options", key: "arenaTarget", type: "select", title: "Opponent Selection",
      desc: "Strategy for picking Arena opponents.",
      choices: ["Lowest Power", "Highest Rating", "First Available"],
    },
  ],
  summon: [
    { kind: "header", title: "Summoning" },
    { sec: "features", key: "autoSummon", type: "toggle", title: "Auto Summon", desc: "Pull on target banner above your gem reserve." },
    { sec: "features", key: "autoFreeSummon", type: "toggle", title: "Auto Free Summon", desc: "Claim free x10 pulls when ready." },
    {
      sec: "options", key: "summonBanner", type: "select", title: "Banner",
      desc: "Standard or limited banner to pull from.",
      choices: [
        { value: "standard", label: "Standard Banner (100/pull)" },
        { value: "queenshounds", label: "The Queen's Hounds (Limited Secret · 1,000/pull)" },
        { value: "goldenage", label: "The Golden Age" },
        { value: "cloverrivals", label: "Clover Rivals" },
        { value: "tempest", label: "Tempest Flames" },
        { value: "magus", label: "Thorns and Magic" },
        { value: "greattomb", label: "The Great Tomb" },
        { value: "adolla", label: "Origin Flame" },
      ],
    },
    {
      sec: "options", key: "summonTier", type: "select", title: "Summon Tier (Luck)",
      desc: "Gold (15x pity / 7.5x rates) and Diamond (75x pity / 25x rates) cost more Gems per pull.",
      choices: [
        { value: "normal", label: "Normal (1x Cost · Pity 1x)" },
        { value: "gold", label: "Gold (15x Cost · Pity 15x · 7.5x Rates)" },
        { value: "diamond", label: "Diamond (75x Cost · Pity 75x · 25x Rates)" },
      ],
    },
    { sec: "options", key: "summonSize", type: "select", title: "Pull Size", desc: "Pull batch count (x50 uses a 2s server cooldown; x10 uses 1s).", choices: ["x50", "x10", "x1"] },
    { sec: "features", key: "smartBannerSniper", type: "toggle", title: "Banner Sniper", desc: "Hold Gems until the featured Mythic matches your combo (Standard banner only)." },
    {
      sec: "options", key: "targetMythicCombo", type: "select", title: "Target Combo",
      desc: "Mythic pool the sniper waits for before spending Gems.",
      choices: [
        { value: "dark_light_any", label: "Dark / Light Mythics Only (Fast Power + Raid)" },
        { value: "brothers_nazarick", label: "Brothers + Nazarick (Fire + Light + 2 Dark)" },
        { value: "mask_brothers", label: "Inherited Mask + Brothers (Water + 2 Fire + Light)" },
        { value: "mask_nazarick", label: "Inherited Mask + Nazarick (Water + Fire + 2 Dark)" },
        { value: "clover_brothers", label: "Clover Rivals + Brothers (Dark + Nature + Fire + Light)" },
        { value: "any_missing", label: "Any 4 Missing Standard Mythics" },
      ],
    },
    { sec: "tuning", key: "gemsToKeep", type: "number", title: "Gems Reserve", desc: "Minimum Gems kept unspent.", min: 0, max: 1000000000, step: 500 },
    { sec: "tuning", key: "summonUntilPower", type: "number", title: "Power Cap", desc: "Stop summoning at this Power (0 = no cap).", min: 0, max: 1000000000, step: 5000 },
    { sec: "tuning", key: "summonBudget", type: "number", title: "Session Budget", desc: "Max Gems per session (0 = unlimited).", min: 0, max: 1000000000, step: 1000 },
    { kind: "header", title: "Team Management" },
    { sec: "features", key: "autoBestTeam", type: "toggle", title: "Auto Best Team", desc: "Equip top 4 heroes within rarity cap." },
    {
      sec: "options", key: "heroMaxEquipRarity", type: "select", title: "Max Equipped Rarity",
      desc: "Cap equipped rarity to keep higher tiers tradeable.",
      choices: ["Any (All Rarities)", "Max Mythic (Keep Secret/Divine Free)", "Max Legendary"],
    },
    { sec: "features", key: "autoLevelTeam", type: "toggle", title: "Auto Level Team", desc: "Spend dupes and XP scrolls on active heroes." },
    { sec: "features", key: "autoAwaken", type: "toggle", title: "Auto Awaken", desc: "Awaken active team heroes when eligible." },
    { sec: "features", key: "useSecretDivine", type: "toggle", title: "Allow Secret / Divine Team", desc: "Permit equipping and leveling Secret/Divine units." },
    { sec: "features", key: "keepSummonedSecretInBag", type: "toggle", title: "Keep Pulled Secrets in Bag", desc: "Leave newly summoned Secret/Divine units unopened in bag." },
    { sec: "features", key: "autoBondFocus", type: "toggle", title: "Auto Bond Focus", desc: "Lock Bond Focus onto an active team hero." },
  ],
  gear: [
    { kind: "header", title: "Equipment & Upgrades" },
    { sec: "features", key: "autoGear", type: "toggle", title: "Auto Equip Gear", desc: "Equip best allowed gear across slots." },
    {
      sec: "options", key: "gearMaxEquipRarity", type: "select", title: "Max Equipped Rarity",
      desc: "Cap worn gear tier so higher drops stay tradeable.",
      choices: ["Any (All Rarities)", "Max Mythic (Keep Secret/Divine Free)", "Max Legendary (Keep Mythic+ Free)", "Max Epic", "None"],
    },
    { sec: "features", key: "autoUnequipAboveCap", type: "toggle", title: "Unequip Above Cap", desc: "Remove worn gear exceeding the rarity cap." },
    { sec: "features", key: "autoUpgradeGear", type: "toggle", title: "Auto Upgrade Gear", desc: "Level up worn gear using Ore." },
    {
      sec: "options", key: "gearUpgradeMinRarity", type: "select", title: "Min Upgrade Rarity",
      desc: "Lowest worn gear rarity to spend Ore on.",
      choices: ["Any", "Epic+", "Legendary+", "Mythic+"],
    },
    { sec: "tuning", key: "maxGearLevel", type: "number", title: "Max Upgrade Level", desc: "Stop upgrading pieces at this level.", min: 1, max: 30, step: 1 },
    { sec: "features", key: "autoLimitBreakGear", type: "toggle", title: "Auto Limit Break", desc: "Star-up worn gear once maxed." },
    { sec: "tuning", key: "maxGearStars", type: "number", title: "Max Gear Stars", desc: "Stop limit-breaking at this star count.", min: 1, max: 10, step: 1 },
    { sec: "features", key: "autoReforgeGear", type: "toggle", title: "Auto Reforge", desc: "Reforge worn gear while above Ore reserve." },
    { sec: "options", key: "reforgeTargetGrade", type: "select", title: "Reforge Target Grade", desc: "Stop reforging once piece hits this grade.", choices: ["S", "A", "B"] },
    { sec: "tuning", key: "oreToKeep", type: "number", title: "Ore Reserve", desc: "Minimum Ore kept before upgrading or reforging.", min: 0, max: 100000000, step: 5000 },
    { kind: "header", title: "Salvage & Crests" },
    { sec: "features", key: "autoSalvage", type: "toggle", title: "Auto Salvage", desc: "Salvage unequipped, unlocked low-tier gear." },
    { sec: "options", key: "salvageUpTo", type: "select", title: "Salvage Up To", desc: "Highest base rarity included in auto salvage.", choices: ["Common", "Rare", "Epic", "Legendary"] },
    { sec: "features", key: "smartSalvageLegend", type: "toggle", title: "Salvage Extra Legendary", desc: "Salvage spare Legendary pieces once team gear is set or bag is full." },
    { sec: "features", key: "autoCrest", type: "toggle", title: "Auto Roll Crests", desc: "Roll crests on active team heroes below target." },
    { sec: "options", key: "crestMinTier", type: "select", title: "Target Crest Tier", desc: "Stop rolling once hero holds this tier.", choices: ["Legendary+", "Mythic+", "Void / Celestial Only"] },
    { sec: "tuning", key: "crestTokensToKeep", type: "number", title: "Crest Token Reserve", desc: "Minimum Crest Tokens kept unspent.", min: 0, max: 1000000, step: 100 },
  ],
  pets: [
    { kind: "header", title: "Pets & Eggs" },
    { sec: "features", key: "autoPets", type: "toggle", title: "Auto Equip Pet", desc: "Equip the strongest allowed pet." },
    {
      sec: "options", key: "equipPet", type: "select", title: "Equip Cap",
      desc: "Highest rarity pet allowed on active slot.",
      choices: ["Best", "Max Mythic (Keep Divine Free)", "Max Epic (Keep Legendary+ Free)", "None"],
    },
    { sec: "features", key: "autoHatchEggs", type: "toggle", title: "Auto Hatch Eggs", desc: "Hatch available eggs in your bag." },
    { sec: "options", key: "hatchEggType", type: "select", title: "Egg Pool", desc: "Which egg types to hatch.", choices: ["Both", "Pet Eggs Only", "Beast Eggs Only"] },
    { sec: "features", key: "autoFusePets", type: "toggle", title: "Auto Fuse Pets", desc: "Merge duplicate pets to raise star rank." },
    { kind: "header", title: "Cleanup" },
    { sec: "features", key: "autoSellCommonPets", type: "toggle", title: "Auto Sell Low-Tier Pets", desc: "Sell extra unlocked pets to free bag space." },
    { sec: "options", key: "sellPetsUpTo", type: "select", title: "Sell Up To", desc: "Max rarity included in pet auto-sell.", choices: ["Common", "Rare", "Epic", "Legendary"] },
    { sec: "features", key: "smartSellLegendPets", type: "toggle", title: "Smart Sell Legendary", desc: "Sell extra Legendary pets once a Mythic pet is equipped." },
    { sec: "features", key: "keepShinyPets", type: "toggle", title: "Protect Shiny Pets", desc: "Never sell shiny pets of any rarity." },
  ],
  social: [
    { kind: "header", title: "Claims & Quests" },
    { sec: "features", key: "autoClaim", type: "toggle", title: "Auto Claim Rewards", desc: "Collect achievements, pass, and milestones." },
    { sec: "features", key: "autoMissions", type: "toggle", title: "Auto Missions", desc: "Claim daily and weekly quest rewards." },
    { sec: "features", key: "autoDaily", type: "toggle", title: "Daily Login", desc: "Claim daily login bonuses." },
    { sec: "features", key: "autoOfflineClaim", type: "toggle", title: "Offline Rewards", desc: "Collect accumulated AFK rewards." },
    { kind: "header", title: "Guild" },
    { sec: "features", key: "autoGuild", type: "toggle", title: "Guild Check-in & Chests", desc: "Daily check-in and guild chest claims." },
    { sec: "features", key: "autoGuildBoss", type: "toggle", title: "Guild Boss", desc: "Run daily Guild Boss attempts." },
    { sec: "features", key: "autoGuildDonate", type: "toggle", title: "Guild Donate", desc: "Contribute daily guild donations." },
    { sec: "options", key: "joinGuild", type: "text", title: "Auto Join Guild", desc: "Guild name to join if currently guildless." },
    { kind: "header", title: "Tavern & Ramen" },
    { sec: "features", key: "autoTavern", type: "toggle", title: "Tavern Quests", desc: "Collect finished runs and dispatch bench heroes." },
    { sec: "options", key: "tavernQuestHours", type: "select", title: "Quest Duration", desc: "Preferred Tavern quest length.", choices: ["Every quest", "1", "4", "8", "24 (VIP)"] },
    { sec: "features", key: "tavernFreeReroll", type: "toggle", title: "Free Daily Reroll", desc: "Use free board reroll when no quests match." },
    { sec: "features", key: "autoRamen", type: "toggle", title: "Auto Ramen Buff", desc: "Cook and eat meals to keep buff active." },
    {
      sec: "options", key: "ramenPreferredMeal", type: "select", title: "Preferred Meal",
      desc: "Auto Best cooks the highest-tier recipe available.",
      choices: [
        "Auto Best", "Cosmic Parfait", "Dragon Bun", "Celestial Shaved Ice",
        "Fire Curry", "Deluxe Sushi", "Meat on Bone", "Ramen", "Taiyaki", "Dango", "Onigiri",
      ],
    },
  ],
  auction: [
    { kind: "header", title: "Auto-Listing (Lv 50+)" },
    { sec: "features", key: "autoAuctionList", type: "toggle", title: "Auto List Items", desc: "List matching unequipped items when a slot is open." },
    { sec: "features", key: "auctionSpamWhenFull", type: "toggle", title: "Retry When Full", desc: "Retry listing every ~2.2s if the 2,000 cap is full." },
    { sec: "features", key: "autoAuctionClaimMail", type: "toggle", title: "Auto Claim Mail", desc: "Collect sold Gems and expired returns from Auction Mail." },
    {
      sec: "options", key: "auctionCategory", type: "select", title: "Listing Category",
      desc: "Item types eligible for auto-listing.",
      choices: [
        "All Matching",
        "Gear (Mythic Only — Keep Secret+)",
        "Gear (Mythic+)",
        "Pets",
        "Units / Fighters (Secret+)",
        "Items / Stacks (Eggs, Bags, Tokens)",
      ],
    },
    {
      sec: "options", key: "auctionGearMinRarity", type: "select", title: "Gear Rarity",
      desc: "Minimum gear tier to list on Auction.",
      choices: [
        "Mythic Only (Keep Secret/Divine Safe)",
        "Mythic+ (Mythic, Limited, Secret, Divine)",
        "Limited+",
        "Secret+",
        "Divine Only",
        "Off (No Gear)",
      ],
    },
    { sec: "features", key: "auctionSkipUpgradedGear", type: "toggle", title: "Skip Enhanced Gear", desc: "Only list fresh +0 drops; protect upgraded pieces." },
    {
      sec: "options", key: "auctionPetMinRarity", type: "select", title: "Pet Rarity",
      desc: "Allowed pet rarities for listing.",
      choices: [
        "Mythic Only (Keep Secret/Divine Safe)",
        "Legendary–Mythic Only (Keep Secret/Divine Safe)",
        "Epic–Mythic Only (Keep Secret/Divine Safe)",
        "Mythic+ (All incl. Divine)",
        "Divine Only",
        "Off (No Pets)",
      ],
    },
    { sec: "features", key: "auctionSkipShinyPets", type: "toggle", title: "Skip Shiny Pets", desc: "Keep shiny pets out of Auction listings." },
    {
      sec: "options", key: "auctionStackKinds", type: "multichip", title: "Allowed Stack Items",
      desc: "Bag stacks eligible when listing Items / Stacks.",
      chips: [
        { val: "mtoken", tag: "Mythic Token" },
        { val: "ekey", tag: "Elem Key" },
        { val: "beast", tag: "Beast Egg" },
        { val: "egg", tag: "Pet Egg" },
        { val: "lootbag", tag: "Loot Bag" },
        { val: "wbbag", tag: "WB Bag" },
        { val: "captoken", tag: "Cap Token" },
      ],
    },
    { sec: "tuning", key: "auctionStackQty", type: "number", title: "Stack Quantity", desc: "Items per listing (0 = all up to 100).", min: 0, max: 100, step: 1 },
    { sec: "options", key: "auctionItemFilter", type: "text", title: "Name Filter (Optional)", desc: "Comma-separated keywords; empty lists any match." },
    { kind: "header", title: "Pricing & Duration" },
    {
      sec: "options", key: "auctionDuration", type: "select", title: "Duration",
      desc: "Listing window length.",
      choices: ["15m", "30m", "1h", "2h"],
    },
    {
      sec: "options", key: "auctionPriceMode", type: "select", title: "Price Mode",
      desc: "Fixed custom start or scaled from game base price.",
      choices: ["Custom Fixed Price", "Auto Min Price", "Min Price x2", "Min Price x5", "Mid Range (25%)"],
    },
    { sec: "tuning", key: "auctionStartPrice", type: "number", title: "Starting Price (Gems)", desc: "Used with Custom Fixed Price (0 = item min).", min: 0, max: 1000000000000, step: 1000 },
    { sec: "tuning", key: "auctionBuyoutPrice", type: "number", title: "Buy Now Price (Gems)", desc: "Optional instant buyout (0 = disabled).", min: 0, max: 1000000000000, step: 5000 },
    { sec: "tuning", key: "auctionMinGemsForFee", type: "number", title: "Fee Gem Buffer", desc: "Minimum Gems kept above non-refundable listing fee.", min: 0, max: 100000000, step: 5000 },
  ],
};

export function getGsSourceForVault(vaultId) {
  if (!store.state) return { features: {}, options: {}, tuning: {} };
  if (vaultId && store.state.vault_game_settings && store.state.vault_game_settings[String(vaultId)]) {
    return store.state.vault_game_settings[String(vaultId)];
  }
  return store.state.game_settings || { features: {}, options: {}, tuning: {} };
}

export function syncGsVaultDropdown() {
  const sel = document.getElementById("gsVaultSelect");
  if (!sel || !store.state) return;
  const vaults = store.state.vaults || [];
  const customMap = store.state.vault_game_settings || {};
  const accounts = store.state.accounts || [];
  const opts = [`<option value="">All Folders (Global Default)</option>`].concat(
    vaults.map((v) => {
      const cnt = accounts.filter((a) => String(a.vault_id || "") === String(v.id)).length;
      const hasCustom = Boolean(customMap[String(v.id)]);
      const lbl = `${v.name} (${cnt} acc)${hasCustom ? " • Custom" : ""}`;
      return `<option value="${escHtml(String(v.id))}">${escHtml(lbl)}</option>`;
    })
  );
  const html = opts.join("");
  if (sel.innerHTML !== html) {
    sel.innerHTML = html;
  }
  if (store.gsSelectedVaultId && !vaults.some((v) => String(v.id) === String(store.gsSelectedVaultId))) {
    store.gsSelectedVaultId = "";
    store.gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault("")));
  }
  sel.value = store.gsSelectedVaultId;
  updateGsScopeSubtitle();
}

export function updateGsScopeSubtitle() {
  const el = document.getElementById("gsScopeSub");
  if (!el || !store.state) return;
  if (!store.gsSelectedVaultId) {
    el.innerHTML = `Default configuration for folders without overrides. <span class="gs-scope-pill">Global</span>`;
    return;
  }
  const v = (store.state.vaults || []).find((x) => String(x.id) === String(store.gsSelectedVaultId));
  const vname = v ? v.name : `Folder #${store.gsSelectedVaultId}`;
  const hasCustom = Boolean((store.state.vault_game_settings || {})[String(store.gsSelectedVaultId)]);
  if (hasCustom) {
    el.innerHTML = `Custom override for <b>${escHtml(vname)}</b>. <span class="gs-scope-pill">Custom</span><button type="button" class="gs-scope-link" onclick="inheritGlobalGameSettings()">Revert to Global</button>`;
  } else {
    el.innerHTML = `Editing <b>${escHtml(vname)}</b> (inheriting Global). Save to create a custom override. <span class="gs-scope-pill inherit">Inherited</span>`;
  }
}

export function selectGsVault(vaultId) {
  store.gsSelectedVaultId = String(vaultId || "");
  store.gsChangedOnly = false;
  store.gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault(store.gsSelectedVaultId)));
  updateGsScopeSubtitle();
  renderGameSettings();
}

export async function inheritGlobalGameSettings() {
  if (!store.gsSelectedVaultId) return;
  const v = (store.state?.vaults || []).find((x) => String(x.id) === String(store.gsSelectedVaultId));
  const vname = v ? v.name : `Folder #${store.gsSelectedVaultId}`;
  if (!confirm(`Hapus setting khusus folder "${vname}" dan ikuti Global Default lagi?`)) return;
  try {
    const saved = await api(`/api/game-settings/reset?vault_id=${encodeURIComponent(store.gsSelectedVaultId)}&inherit_global=true`, {
      method: "POST",
    });
    if (store.state?.vault_game_settings) delete store.state.vault_game_settings[String(store.gsSelectedVaultId)];
    store.gsDraft = JSON.parse(JSON.stringify(saved));
    store.gsChangedOnly = false;
    syncGsVaultDropdown();
    renderGameSettings();
    showToast(`Folder "${vname}" sekarang mengikuti Global Default.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export const GS_CLIENT_FALLBACK_DEFAULTS = {
  features: {
    keepSummonedSecretInBag: true,
    autoAuctionList: false,
    autoAuctionClaimMail: true,
    auctionSpamWhenFull: true,
    auctionSkipUpgradedGear: true,
    auctionSkipShinyPets: true,
  },
  options: {
    summonTier: "normal",
    auctionCategory: "All Matching",
    auctionGearMinRarity: "Mythic Only (Keep Secret/Divine Safe)",
    auctionPetMinRarity: "Mythic Only (Keep Secret/Divine Safe)",
    auctionStackKinds: "mtoken, ekey, beast",
    auctionItemFilter: "",
    auctionDuration: "1h",
    auctionPriceMode: "Custom Fixed Price",
  },
  tuning: {
    auctionStartPrice: 0,
    auctionBuyoutPrice: 0,
    auctionStackQty: 1,
    auctionMinGemsForFee: 0,
  },
};

export function getGsDefaults() {
  const srv = (store.state && store.state.game_settings_defaults) || { features: {}, options: {}, tuning: {} };
  return {
    features: { ...GS_CLIENT_FALLBACK_DEFAULTS.features, ...(srv.features || {}) },
    options: { ...GS_CLIENT_FALLBACK_DEFAULTS.options, ...(srv.options || {}) },
    tuning: { ...GS_CLIENT_FALLBACK_DEFAULTS.tuning, ...(srv.tuning || {}) },
  };
}

export function normGsVal(item, v) {
  if (item.type === "toggle") return Boolean(v);
  if (item.type === "number") return Number(v ?? 0);
  if (item.type === "multichip") {
    return String(v ?? "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean)
      .sort()
      .join(",");
  }
  return String(v ?? "").trim();
}

export function isGsItemChanged(item) {
  if (!store.gsDraft || !item || item.kind === "header") return false;
  const defs = getGsDefaults();
  const defVal = (defs[item.sec] || {})[item.key];
  const rawCur = (store.gsDraft[item.sec] || {})[item.key];
  const curVal = rawCur !== undefined ? rawCur : defVal;
  if (curVal === undefined && defVal === undefined) return false;
  return normGsVal(item, curVal) !== normGsVal(item, defVal);
}

export function isGsDirty() {
  if (!store.gsDraft || !store.state) return false;
  const saved = getGsSourceForVault(store.gsSelectedVaultId);
  const defs = getGsDefaults();
  for (const list of Object.values(GS_SCHEMA)) {
    for (const item of list) {
      if (item.kind === "header") continue;
      const defVal = (defs[item.sec] || {})[item.key];
      const curRaw = (store.gsDraft[item.sec] || {})[item.key];
      const savRaw = (saved[item.sec] || {})[item.key];
      const curVal = curRaw !== undefined ? curRaw : defVal;
      const savVal = savRaw !== undefined ? savRaw : defVal;
      if (normGsVal(item, curVal) !== normGsVal(item, savVal)) return true;
    }
  }
  return false;
}

export function discardGsChanges() {
  store.gsDraft = JSON.parse(JSON.stringify(getGsSourceForVault(store.gsSelectedVaultId)));
  renderGameSettings();
}

export function detectActiveGsPreset() {
  if (!store.gsDraft) return null;
  const mode = String(store.gsDraft.options?.mode || "");
  if (mode === "No Script (AFK Only)") return "none";
  if (mode.includes("Kaitun v1")) return "kaitun";
  if (mode.includes("Kaitun v2")) return "kaitun_v2";
  if (mode === "Endgame Farm") return "endgame_farm";
  if (mode === "Fast Level (Infinity)") return "fast_level";
  if (mode === "Auto Balanced") return "balanced";
  if (mode === "Fast Gems") {
    if (String(store.gsDraft.options?.gearMaxEquipRarity || "").includes("Max Legendary")) return "trade_farmer";
    return "fast_gems";
  }
  return null;
}

export function updateGsChangedIndicators() {
  let totalChanged = 0;
  const bySec = {};
  for (const [secName, list] of Object.entries(GS_SCHEMA)) {
    let cnt = 0;
    for (const item of list) {
      if (isGsItemChanged(item)) cnt++;
    }
    bySec[secName] = cnt;
    totalChanged += cnt;
  }

  const badge = document.getElementById("gsChangedBadge");
  if (badge) {
    if (totalChanged > 0) {
      badge.classList.remove("hidden");
      badge.classList.toggle("active", store.gsChangedOnly);
      badge.textContent = store.gsChangedOnly
        ? `${totalChanged} modified ✕`
        : `${totalChanged} modified`;
    } else {
      store.gsChangedOnly = false;
      badge.classList.add("hidden");
      badge.classList.remove("active");
    }
  }

  const resetBtn = document.getElementById("btnGsReset");
  if (resetBtn) {
    resetBtn.disabled = totalChanged === 0;
    resetBtn.style.opacity = totalChanged === 0 ? "0.45" : "1";
  }

  const dirty = isGsDirty();
  document.getElementById("gsSaveBar")?.classList.toggle("hidden", !dirty);
  const saveBtn = document.getElementById("btnGsSave");
  if (saveBtn) saveBtn.classList.toggle("gs-save-pulse", dirty);

  const activePreset = detectActiveGsPreset();
  document.querySelectorAll("#gsPresetsBar .gs-preset-pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.preset === activePreset);
  });

  document.querySelectorAll("#gsNav .gs-nav-btn").forEach((btn) => {
    const sec = btn.dataset.sec;
    const cnt = bySec[sec] || 0;
    let pill = btn.querySelector(".gs-nav-diff-pill");
    if (cnt > 0) {
      if (!pill) {
        pill = document.createElement("span");
        pill.className = "gs-nav-diff-pill";
        btn.appendChild(pill);
      }
      pill.textContent = String(cnt);
    } else if (pill) {
      pill.remove();
    }
  });
}

export function toggleGsChangedOnly() {
  store.gsChangedOnly = !store.gsChangedOnly;
  renderGameSettings();
}

export function resetGsField(sec, key) {
  if (!store.gsDraft) return;
  const defs = getGsDefaults();
  if (!store.gsDraft[sec]) store.gsDraft[sec] = {};
  if (defs[sec] && defs[sec][key] !== undefined) {
    store.gsDraft[sec][key] = defs[sec][key];
  } else {
    delete store.gsDraft[sec][key];
  }
  renderGameSettings();
}

export function switchGsSection(sec) {
  if (sec === "scripts" && !store.isOwner) {
    return showToast("Hanya Owner yang dapat mengakses semua script.", true);
  }
  store.gsSection = sec;
  store.gsChangedOnly = false;
  document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.sec === sec);
  });
  renderGameSettings();
}

export function getGsActiveScriptMeta() {
  const vaults = store.state?.vaults || [];
  const profiles = store.state?.profiles || [];
  const scripts = store.state?.scripts || [];
  const v = store.gsSelectedVaultId
    ? vaults.find((x) => String(x.id) === String(store.gsSelectedVaultId))
    : null;

  let targetProfile = null;
  if (v && v.game_default_profile_id) {
    targetProfile = profiles.find((p) => Number(p.id) === Number(v.game_default_profile_id)) || null;
  }
  if (!targetProfile && v && v.place_id) {
    targetProfile = profiles.find((p) => Number(p.place_id) === Number(v.place_id)) || null;
  }
  if (!targetProfile) targetProfile = profiles[0] || null;

  const overrideScriptId = v && v.script_id != null ? Number(v.script_id) : null;
  const fallbackScriptId = targetProfile && targetProfile.script_id != null ? Number(targetProfile.script_id) : null;
  const effectiveScriptId = overrideScriptId !== null ? overrideScriptId : fallbackScriptId;
  const isNoScript = effectiveScriptId === 0;
  const effectiveScript = effectiveScriptId != null && effectiveScriptId > 0
    ? scripts.find((s) => Number(s.id) === effectiveScriptId) || null
    : null;
  const fallbackScript = fallbackScriptId != null && fallbackScriptId > 0
    ? scripts.find((s) => Number(s.id) === fallbackScriptId) || null
    : null;

  return {
    vault: v,
    profile: targetProfile,
    overrideScriptId,
    fallbackScriptId,
    effectiveScriptId,
    isNoScript,
    effectiveScript,
    fallbackScript,
    scopeLabel: v ? `Folder: ${v.name}` : (targetProfile ? `Default (${targetProfile.name})` : "Default Profile"),
    gameName: v?.game_name || "Anime Pixel Legends",
  };
}

export function syncGsOwnerScriptBar() {
  const meta = getGsActiveScriptMeta();
  const gameTag = document.getElementById("gsGameTag");
  if (gameTag) gameTag.textContent = meta.gameName;

  const bar = document.getElementById("gsOwnerScriptBar");
  if (bar) bar.classList.toggle("hidden", !store.isOwner);
  document.getElementById("gsNavOwnerSep")?.classList.toggle("hidden", !store.isOwner);
  document.getElementById("gsNavScripts")?.classList.toggle("hidden", !store.isOwner);
  if (!store.isOwner || !store.state) return;

  setTxt("gsOwnerScriptScope", meta.scopeLabel);
  const ovBadge = document.getElementById("gsOwnerScriptOverrideBadge");
  if (ovBadge) {
    ovBadge.classList.toggle("hidden", !(meta.vault && meta.overrideScriptId != null));
  }

  const sel = document.getElementById("gsQuickScriptSelect");
  if (!sel) return;
  const scripts = store.state.scripts || [];
  const defaultLbl = meta.vault
    ? `Default (${meta.fallbackScript ? meta.fallbackScript.name : "Tanpa Script"})`
    : "-- No Script (Pure AFK) --";
  const currentVal = meta.vault
    ? (meta.overrideScriptId != null ? String(meta.overrideScriptId) : "")
    : (meta.fallbackScriptId != null ? String(meta.fallbackScriptId) : "");
  const syncKey = `${store.gsSelectedVaultId}|${currentVal}|${scripts.map((s) => `${s.id}:${s.name}`).join(",")}`;
  if (store._lastGsQuickScriptKey !== syncKey) {
    store._lastGsQuickScriptKey = syncKey;
    sel.innerHTML =
      `<option value="">${escHtml(defaultLbl)}</option>` +
      (meta.vault ? `<option value="0">-- No Script (Pure AFK) --</option>` : "") +
      scripts.map((s) => `<option value="${s.id}">#${s.id} · ${escHtml(s.name)}</option>`).join("");
    sel.value = currentVal;
  }
}

export async function applyGsQuickScript(explicitScriptId = undefined) {
  if (!store.isOwner) return showToast("Hanya Owner yang dapat mengganti script.", true);
  const meta = getGsActiveScriptMeta();
  let rawVal = explicitScriptId;
  if (rawVal === undefined) {
    rawVal = document.getElementById("gsQuickScriptSelect")?.value ?? "";
  }
  const script_id = rawVal === "" || rawVal === null ? null : Number(rawVal);
  const payload = meta.vault
    ? { vault_id: Number(meta.vault.id), script_id }
    : { vault_id: null, profile_id: meta.profile ? Number(meta.profile.id) : null, script_id };
  try {
    await api("/api/admin/folder-script", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    store._lastGsQuickScriptKey = "";
    await hooks.refreshOnce();
    syncGsOwnerScriptBar();
    renderGameSettings();
    const chosen = script_id != null && script_id > 0 ? (store.state?.scripts || []).find((s) => Number(s.id) === script_id) : null;
    const scLabel = script_id === 0 ? "No Script (Pure AFK)" : (chosen ? chosen.name : (meta.vault ? "Default Profile" : "No Script (Pure AFK)"));
    showToast(`Script ${meta.scopeLabel} → '${scLabel}' (hot-reload ~12s).`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export function openGsScriptEditor(scriptId = null, duplicate = false) {
  if (!store.isOwner) return;
  if (scriptId != null) {
    const sc = (store.state?.scripts || []).find((s) => Number(s.id) === Number(scriptId));
    if (!sc) return;
    store.gsScriptEditorState = {
      id: duplicate ? null : Number(sc.id),
      name: duplicate ? `${sc.name} (Copy)` : sc.name,
      description: sc.description || "",
      code: sc.code || "",
    };
  } else {
    store.gsScriptEditorState = {
      id: null,
      name: "",
      description: "",
      code: '-- Custom Luau Script\nprint("[LOG] Script started")\n',
    };
  }
  renderGameSettings();
}

export function closeGsScriptEditor() {
  store.gsScriptEditorState = null;
  renderGameSettings();
}

export async function saveGsInlineScript(applyAfterSave = false) {
  if (!store.isOwner || !store.gsScriptEditorState) return;
  const name = String(store.gsScriptEditorState.name || "").trim();
  const description = String(store.gsScriptEditorState.description || "").trim();
  const code = String(store.gsScriptEditorState.code || "");
  if (!name) return showToast("Nama script wajib diisi.", true);
  if (!code.trim()) return showToast("Kode Luau script tidak boleh kosong.", true);
  try {
    let savedId = store.gsScriptEditorState.id;
    if (savedId != null) {
      await api(`/api/scripts/${savedId}`, {
        method: "PUT",
        body: JSON.stringify({ name, description, code }),
      });
    } else {
      const res = await api("/api/scripts", {
        method: "POST",
        body: JSON.stringify({ name, description, code }),
      });
      savedId = Number(res.id);
    }
    store.gsScriptEditorState = null;
    store._lastGsQuickScriptKey = "";
    await hooks.refreshOnce();
    if (applyAfterSave && savedId) {
      await applyGsQuickScript(savedId);
    } else {
      syncGsOwnerScriptBar();
      renderGameSettings();
      showToast(`Script '${name}' disimpan (hot-reload aktif).`);
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function deleteGsScript(scriptId) {
  if (!store.isOwner) return;
  const sc = (store.state?.scripts || []).find((s) => Number(s.id) === Number(scriptId));
  if (!sc) return;
  if (!confirm(`Hapus script #${sc.id} "${sc.name}" permanen? Folder/profile yang memakai script ini akan kembali ke Default.`)) return;
  try {
    await api(`/api/scripts/${scriptId}`, { method: "DELETE" });
    if (store.gsScriptEditorState && Number(store.gsScriptEditorState.id) === Number(scriptId)) {
      store.gsScriptEditorState = null;
    }
    store._lastGsQuickScriptKey = "";
    await hooks.refreshOnce();
    syncGsOwnerScriptBar();
    renderGameSettings();
    showToast(`Script '${sc.name}' dihapus.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export function renderGsOwnerScriptsSection() {
  const meta = getGsActiveScriptMeta();
  const scripts = store.state?.scripts || [];
  const vaults = store.state?.vaults || [];
  const profiles = store.state?.profiles || [];
  const q = (document.getElementById("gsFilterInput")?.value || "").toLowerCase().trim();
  const filtered = scripts.filter(
    (s) => !q || `${s.id} ${s.name} ${s.description || ""}`.toLowerCase().includes(q)
  );

  const fmtSize = (code) => {
    const len = (code || "").length;
    return len >= 1024 ? `${(len / 1024).toFixed(1)} KB` : `${len} B`;
  };

  const defaultLbl = meta.vault
    ? `Default (${meta.fallbackScript ? `#${meta.fallbackScript.id} · ${meta.fallbackScript.name}` : "No Script"})`
    : "-- No Script (Pure AFK) --";
  const selVal = meta.vault
    ? (meta.overrideScriptId != null ? String(meta.overrideScriptId) : "")
    : (meta.fallbackScriptId != null ? String(meta.fallbackScriptId) : "");

  const assignCard = `
    <div class="gs-group">
      <div class="gs-section-hdr">Active Script Assignment (Owner Only)</div>
      <div class="gs-group-card">
        <div class="gs-row">
          <div class="gs-row-meta">
            <div class="gs-row-title">
              ${escHtml(meta.scopeLabel)}
              <span class="gs-scope-pill ${meta.vault && meta.overrideScriptId == null ? "inherit" : ""}">
                ${meta.vault ? (meta.overrideScriptId != null ? "Folder Override" : "Follows Default") : "Global Default"}
              </span>
            </div>
            <div class="gs-row-desc">
              Script aktif: <strong style="color:var(--text);">${escHtml(meta.isNoScript ? "No Script (Pure AFK)" : meta.effectiveScript ? `#${meta.effectiveScript.id} · ${meta.effectiveScript.name}` : "No Script (Pure AFK)")}</strong>
              · Perubahan otomatis hot-reload ke tab aktif (~12 detik) dan tidak terlihat oleh user biasa.
            </div>
          </div>
          <div class="gs-sc-assign-ctrls">
            <select id="gsSectionScriptSelect" class="gs-ctrl-select" style="min-width:240px;">
              <option value="">${escHtml(defaultLbl)}</option>
              ${meta.vault ? `<option value="0" ${selVal === "0" ? "selected" : ""}>-- No Script (Pure AFK) --</option>` : ""}
              ${scripts
                .map((s) => `<option value="${s.id}" ${selVal === String(s.id) ? "selected" : ""}>#${s.id} · ${escHtml(s.name)}</option>`)
                .join("")}
            </select>
            <button type="button" class="btn btn-cyan btn-sm" onclick="applyGsQuickScript(document.getElementById('gsSectionScriptSelect')?.value)">Apply</button>
            ${meta.vault && meta.overrideScriptId != null
              ? `<button type="button" class="btn btn-ghost btn-sm" onclick="applyGsQuickScript('')">Reset</button>`
              : ""}
          </div>
        </div>
      </div>
    </div>`;

  const editorCard = store.gsScriptEditorState
    ? `
    <div class="gs-group">
      <div class="gs-section-hdr">${store.gsScriptEditorState.id != null ? `Edit Script #${store.gsScriptEditorState.id}` : "New Luau Script"}</div>
      <div class="gs-group-card gs-sc-editor">
        <div class="gs-sc-editor-grid">
          <div class="field">
            <label>Script Name</label>
            <input type="text" class="gs-ctrl-text" style="width:100%;" value="${escHtml(store.gsScriptEditorState.name)}" placeholder="e.g. Chop a Tree Auto-Farm" oninput="updateGsScriptEditorField('name', this.value)" />
          </div>
          <div class="field">
            <label>Description</label>
            <input type="text" class="gs-ctrl-text" style="width:100%;" value="${escHtml(store.gsScriptEditorState.description)}" placeholder="Ringkasan fitur script..." oninput="updateGsScriptEditorField('description', this.value)" />
          </div>
        </div>
        <div class="field" style="margin-top:10px;">
          <label>Luau Source Code</label>
          <textarea class="gs-sc-textarea mono" rows="12" spellcheck="false" oninput="updateGsScriptEditorField('code', this.value)">${escHtml(store.gsScriptEditorState.code)}</textarea>
        </div>
        <div class="gs-sc-editor-actions">
          <button type="button" class="btn btn-ghost btn-sm" onclick="closeGsScriptEditor()">Cancel</button>
          <div class="btn-group">
            <button type="button" class="btn btn-ghost btn-sm" onclick="saveGsInlineScript(false)">Save Script</button>
            <button type="button" class="btn btn-cyan btn-sm" onclick="saveGsInlineScript(true)">Save &amp; Use on ${escHtml(meta.vault ? meta.vault.name : "Default")}</button>
          </div>
        </div>
      </div>
    </div>`
    : "";

  const libRows =
    filtered.length === 0
      ? `<div class="empty-state" style="padding:20px;">Tidak ada script yang cocok dengan pencarian.</div>`
      : filtered
          .map((s) => {
            const isEff = meta.effectiveScriptId === Number(s.id);
            const isOv = meta.vault && meta.overrideScriptId === Number(s.id);
            const usedProfs = profiles.filter((p) => Number(p.script_id) === Number(s.id)).length;
            const usedFolders = vaults.filter((v) => Number(v.script_id) === Number(s.id)).length;
            const usageParts = [];
            if (usedProfs > 0) usageParts.push(`${usedProfs} profile`);
            if (usedFolders > 0) usageParts.push(`${usedFolders} folder`);
            const usageText = usageParts.length ? usageParts.join(" · ") : "standby";
            return `
              <div class="gs-sc-row ${isEff ? "active" : ""}">
                <div class="gs-sc-meta">
                  <div class="gs-sc-title-row">
                    <span class="mono gs-sc-id">#${s.id}</span>
                    <strong>${escHtml(s.name)}</strong>
                    ${isOv ? `<span class="gs-sc-active-pill">ACTIVE OVERRIDE</span>` : isEff ? `<span class="gs-sc-active-pill default">ACTIVE</span>` : ""}
                  </div>
                  <div class="gs-sc-desc">${escHtml(s.description || "Custom Luau script")} · <span class="mono">${fmtSize(s.code)}</span> · <span class="mono">${usageText}</span></div>
                </div>
                <div class="gs-sc-actions">
                  ${!isEff || (meta.vault && !isOv)
                    ? `<button type="button" class="btn-xs btn-cyan-ghost" onclick="applyGsQuickScript(${s.id})">Use Here</button>`
                    : `<span class="muted-xs mono" style="padding:0 6px;">In Use</span>`}
                  <button type="button" class="btn-xs btn-ghost" onclick="openGsScriptEditor(${s.id}, false)">Edit</button>
                  <button type="button" class="btn-xs btn-ghost" onclick="openGsScriptEditor(${s.id}, true)">Copy</button>
                  <button type="button" class="btn-xs btn-danger-ghost" onclick="deleteGsScript(${s.id})">Delete</button>
                </div>
              </div>`;
          })
          .join("");

  const libraryCard = `
    <div class="gs-group">
      <div class="gs-sc-lib-hdr">
        <div class="gs-section-hdr" style="margin:0;">All Available Scripts (${filtered.length})</div>
        <button type="button" class="btn btn-cyan btn-sm" onclick="openGsScriptEditor(null, false)">+ New Script</button>
      </div>
      <div class="gs-group-card gs-sc-list">${libRows}</div>
    </div>`;

  return assignCard + editorCard + libraryCard;
}

export function toggleGsChip(sec, key, val) {
  if (!store.gsDraft) return;
  if (!store.gsDraft[sec]) store.gsDraft[sec] = {};
  const cur = String(store.gsDraft[sec][key] || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const idx = cur.findIndex((x) => x.toLowerCase() === val.toLowerCase());
  if (idx >= 0) cur.splice(idx, 1);
  else cur.push(val);
  store.gsDraft[sec][key] = cur.join(", ");
  renderGameSettings();
}

export function renderGsItem(item) {
  if (item.kind === "header") return "";
  const defs = getGsDefaults();
  const bucket = (store.gsDraft && store.gsDraft[item.sec]) || {};
  const val = bucket[item.key] !== undefined ? bucket[item.key] : (defs[item.sec] || {})[item.key];
  const changed = isGsItemChanged(item);
  const rowCls = changed ? "gs-row gs-row-changed" : "gs-row";
  const rowAttr = `data-gs-sec="${escHtml(item.sec)}" data-gs-key="${escHtml(item.key)}"`;
  const resetHtml = changed
    ? `<button type="button" class="gs-row-reset" onclick="resetGsField('${item.sec}','${item.key}')" title="Reset to default">↺</button>`
    : "";

  if (item.type === "toggle") {
    return `
      <div class="${rowCls}" ${rowAttr}>
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
        <label class="switch">
          <input type="checkbox" ${val ? "checked" : ""} onchange="setGsField('${item.sec}','${item.key}',this.checked,true)" />
          <span class="slider"></span>
        </label>
      </div>`;
  }
  if (item.type === "multichip") {
    const selected = String(val || "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    const chipsHtml = item.chips
      .map((ch) => {
        const isOn = selected.includes(ch.val.toLowerCase()) || (ch.tag && selected.includes(ch.tag.toLowerCase()));
        return `<button type="button" class="gs-chip ${isOn ? "active" : ""}" onclick="toggleGsChip('${item.sec}','${item.key}','${escHtml(ch.val)}')">
          <span>${escHtml(ch.val)}</span>
          ${ch.tag ? `<span class="gs-chip-tag">${escHtml(ch.tag)}</span>` : ""}
        </button>`;
      })
      .join("");
    return `
      <div class="${rowCls} gs-row-stack" ${rowAttr}>
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
        <div class="gs-chip-grid">${chipsHtml}</div>
      </div>`;
  }
  if (item.type === "select") {
    const optsHtml = item.choices
      .map((c) => {
        const v = typeof c === "object" ? c.value : c;
        const lbl = typeof c === "object" ? c.label : c;
        return `<option value="${escHtml(v)}" ${String(val ?? "") === String(v) ? "selected" : ""}>${escHtml(lbl)}</option>`;
      })
      .join("");
    return `
      <div class="${rowCls}" ${rowAttr}>
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
        <select class="gs-ctrl-select" onchange="setGsField('${item.sec}','${item.key}',this.value,true)">${optsHtml}</select>
      </div>`;
  }
  if (item.type === "number") {
    return `
      <div class="${rowCls}" ${rowAttr}>
        <div class="gs-row-meta">
          <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
          <div class="gs-row-desc">${escHtml(item.desc)}</div>
        </div>
        <input type="number" class="mono gs-ctrl-num" min="${item.min ?? 0}" max="${item.max ?? 999999999}" step="${item.step ?? 1}" value="${val ?? 0}" oninput="setGsField('${item.sec}','${item.key}',Number(this.value),false)" />
      </div>`;
  }
  return `
    <div class="${rowCls}" ${rowAttr}>
      <div class="gs-row-meta">
        <div class="gs-row-title">${escHtml(item.title)}${resetHtml}</div>
        <div class="gs-row-desc">${escHtml(item.desc)}</div>
      </div>
      <input type="text" class="gs-ctrl-text" value="${escHtml(val ?? "")}" oninput="setGsField('${item.sec}','${item.key}',this.value,false)" />
    </div>`;
}

export function renderGsGrouped(items, fallbackTitle = "") {
  const groups = [];
  let cur = null;
  for (const it of items) {
    if (it.kind === "header") {
      cur = { title: it.title, rows: [] };
      groups.push(cur);
    } else {
      if (!cur) {
        cur = { title: fallbackTitle, rows: [] };
        groups.push(cur);
      }
      cur.rows.push(it);
    }
  }
  return groups
    .filter((g) => g.rows.length > 0)
    .map(
      (g) => `
      <div class="gs-group">
        ${g.title ? `<div class="gs-section-hdr">${escHtml(g.title)}</div>` : ""}
        <div class="gs-group-card">${g.rows.map(renderGsItem).join("")}</div>
      </div>`
    )
    .join("");
}

export function renderGameSettings() {
  syncGsOwnerScriptBar();
  if (!store.gsDraft) return;
  const body = document.getElementById("gsBody");
  if (!body) return;
  const q = (document.getElementById("gsFilterInput")?.value || "").toLowerCase().trim();

  updateGsChangedIndicators();

  if (store.gsSection === "scripts") {
    if (!store.isOwner) {
      store.gsSection = "general";
      document.querySelectorAll("#gsNav .gs-nav-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.sec === "general");
      });
    } else {
      body.innerHTML = renderGsOwnerScriptsSection();
      return;
    }
  }

  if (store.gsChangedOnly) {
    const allItems = Object.values(GS_SCHEMA).flat().filter((it) => it.kind !== "header" && isGsItemChanged(it));
    const hits = q
      ? allItems.filter((it) => `${it.key} ${it.title} ${it.desc}`.toLowerCase().includes(q))
      : allItems;
    body.innerHTML = hits.length
      ? renderGsGrouped(hits, `Modified from default (${hits.length})`)
      : `<div class="empty-state">All settings match defaults.</div>`;
    return;
  }

  if (q) {
    const allItems = Object.values(GS_SCHEMA).flat().filter((it) => it.kind !== "header");
    const hits = allItems.filter((it) => `${it.key} ${it.title} ${it.desc}`.toLowerCase().includes(q));
    body.innerHTML = hits.length
      ? renderGsGrouped(hits, `Search results (${hits.length})`)
      : `<div class="empty-state">No matching settings.</div>`;
    return;
  }

  const list = GS_SCHEMA[store.gsSection] || GS_SCHEMA.general;
  body.innerHTML = renderGsGrouped(list);
}

export function setGsField(section, key, value, rerender = false) {
  if (!store.gsDraft) return;
  if (!store.gsDraft[section]) store.gsDraft[section] = {};
  store.gsDraft[section][key] = value;
  if (rerender) {
    renderGameSettings();
  } else {
    updateGsChangedIndicators();
    const row = document.querySelector(`#gsBody .gs-row[data-gs-sec="${section}"][data-gs-key="${key}"]`);
    if (row) {
      const item = Object.values(GS_SCHEMA).flat().find((it) => it.sec === section && it.key === key);
      if (item) row.classList.toggle("gs-row-changed", isGsItemChanged(item));
    }
  }
}

export async function resetGameSettings() {
  const v = store.gsSelectedVaultId
    ? (store.state?.vaults || []).find((x) => String(x.id) === String(store.gsSelectedVaultId))
    : null;
  const scopeLabel = v ? `folder "${v.name}"` : "Global Default";
  if (!confirm(`Reset semua Game Settings untuk ${scopeLabel} ke pengaturan default?`)) return;
  try {
    const q = store.gsSelectedVaultId ? `?vault_id=${encodeURIComponent(store.gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings/reset${q}`, { method: "POST" });
    store.gsDraft = JSON.parse(JSON.stringify(saved));
    if (store.state) {
      if (store.gsSelectedVaultId) {
        store.state.vault_game_settings = store.state.vault_game_settings || {};
        store.state.vault_game_settings[String(store.gsSelectedVaultId)] = saved;
      } else {
        store.state.game_settings = saved;
      }
    }
    store.gsChangedOnly = false;
    syncGsVaultDropdown();
    renderGameSettings();
    showToast(`Game Settings (${scopeLabel}) di-reset ke default.`);
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function saveGameSettings() {
  try {
    const q = store.gsSelectedVaultId ? `?vault_id=${encodeURIComponent(store.gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings${q}`, {
      method: "PUT",
      body: JSON.stringify(store.gsDraft),
    });
    store.gsDraft = JSON.parse(JSON.stringify(saved));
    if (store.state) {
      if (store.gsSelectedVaultId) {
        store.state.vault_game_settings = store.state.vault_game_settings || {};
        store.state.vault_game_settings[String(store.gsSelectedVaultId)] = saved;
      } else {
        store.state.game_settings = saved;
      }
    }
    syncGsVaultDropdown();
    renderGameSettings();
    const v = store.gsSelectedVaultId
      ? (store.state?.vaults || []).find((x) => String(x.id) === String(store.gsSelectedVaultId))
      : null;
    showToast(
      v
        ? `Settings saved for folder "${v.name}" — active tabs auto-apply within ~12s.`
        : "Global settings saved — active tabs auto-apply within ~12s."
    );
  } catch (err) {
    showToast(err.message, true);
  }
}

export async function exportGameSettings() {
  const txt = JSON.stringify(store.gsDraft, null, 2);
  const ok = await copyTextToClipboard(txt);
  showToast(ok ? "Settings JSON copied." : "Gagal copy JSON ke clipboard.", !ok);
}

export async function importGameSettings() {
  const raw = prompt("Paste Settings JSON:");
  if (!raw) return;
  try {
    const parsed = JSON.parse(raw);
    const q = store.gsSelectedVaultId ? `?vault_id=${encodeURIComponent(store.gsSelectedVaultId)}` : "";
    const saved = await api(`/api/game-settings${q}`, {
      method: "PUT",
      body: JSON.stringify(parsed),
    });
    store.gsDraft = JSON.parse(JSON.stringify(saved));
    if (store.state) {
      if (store.gsSelectedVaultId) {
        store.state.vault_game_settings = store.state.vault_game_settings || {};
        store.state.vault_game_settings[String(store.gsSelectedVaultId)] = saved;
      } else {
        store.state.game_settings = saved;
      }
    }
    syncGsVaultDropdown();
    renderGameSettings();
    showToast("Settings imported.");
  } catch (err) {
    showToast("Invalid JSON: " + err.message, true);
  }
}

export function updateGsScriptEditorField(field, value) {
  if (store.gsScriptEditorState && field) {
    store.gsScriptEditorState[field] = value;
  }
}
