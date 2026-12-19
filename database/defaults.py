"""Default starter script and Game Settings schema constants."""

from __future__ import annotations

from typing import Any

DEFAULT_SCRIPT_NAME = "TrackStats Starter (AFK)"
DEFAULT_SCRIPT_CODE = """-- NaathFarm TrackStats Starter Script
-- Kirim baris JSON berawalan [TRACKSTATS] ke stdout agar langsung tampil di Dashboard Web!
local Players = game:GetService("Players")
local LocalPlayer = Players.LocalPlayer

local function esc(s)
    return tostring(s or "-")
        :gsub("\\\\", "\\\\\\\\")
        :gsub('"', '\\\\"')
        :gsub("\\n", " ")
        :gsub("\\r", "")
end

local function report(primary, secondary, activity)
    print(string.format(
        '[TRACKSTATS] {"primary":"%s","secondary":"%s","activity":"%s"}',
        esc(primary), esc(secondary), esc(activity)
    ))
end

report("Joined", "0 Players", "Initializing")

local ticks = 0
while true do
    ticks += 1
    local count = #Players:GetPlayers()
    local leaderstats = LocalPlayer and LocalPlayer:FindFirstChild("leaderstats")
    local stat1 = "Tick #" .. tostring(ticks)
    local stat2 = tostring(count) .. " in server"

    if leaderstats then
        local children = leaderstats:GetChildren()
        if children[1] then
            stat1 = children[1].Name .. ": " .. tostring(children[1].Value)
        end
        if children[2] then
            stat2 = children[2].Name .. ": " .. tostring(children[2].Value)
        end
    end

    report(stat1, stat2, "AFK Monitoring")
    task.wait(10)
end
"""

SAFE_KEEP_FEATURES = frozenset(
    {
        "keepShinyPets",
        "keepSummonedSecretInBag",
        "auctionSkipUpgradedGear",
        "auctionSkipShinyPets",
        "ctIncludeGiantAsMutated",
        "ctKeepMutatedFruits",
    }
)

DEFAULT_GAME_SETTINGS: dict[str, dict[str, Any]] = {
    "features": {
        "autoStory": True,
        "autoHardNightmare": True,
        "autoSummon": True,
        "autoFreeSummon": True,
        "smartBannerSniper": False,
        "autoBestTeam": True,
        "autoLevelTeam": True,
        "autoGear": True,
        "autoUpgradeGear": True,
        "autoLimitBreakGear": True,
        "autoReforgeGear": False,
        "autoUnequipAboveCap": True,
        "autoAwaken": True,
        "autoCrest": True,
        "autoSalvage": True,
        "smartSalvageLegend": True,
        "autoPets": True,
        "autoHatchEggs": False,
        "autoFusePets": True,
        "autoSellCommonPets": True,
        "smartSellLegendPets": True,
        "keepShinyPets": True,
        "autoClaim": True,
        "autoMissions": True,
        "autoDaily": True,
        "autoOfflineClaim": True,
        "autoWorldBoss": True,
        "autoOpenWbBags": True,
        "autoRaid": True,
        "raidAutoRepeat": True,
        "autoBossRush": True,
        "autoElementalRush": True,
        "autoArena": True,
        "autoGuild": True,
        "autoGuildBoss": True,
        "autoGuildDonate": False,
        "autoTavern": True,
        "tavernFreeReroll": False,
        "autoRamen": True,
        "autoBondFocus": True,
        "auto2xSpeed": True,
        "keepAutoUltsOn": True,
        "autoWaveStallReset": True,
        "autoRedeemBuiltinCodes": True,
        "fightSecretBoss": False,
        "useSecretDivine": False,
        "keepSummonedSecretInBag": True,
        "autoAuctionList": False,
        "autoAuctionClaimMail": True,
        "auctionSpamWhenFull": True,
        "auctionSkipUpgradedGear": True,
        "auctionSkipShinyPets": True,
        # Chop a Tree and Grow an Egg (place_id 86473586185495) live TrackStats & Auto-Action settings
        "ctTrackTimePoints": True,
        "ctTrackCashAndForce": True,
        "ctTrackEggsAndPets": True,
        "ctTrackBackpackTools": True,
        "ctStallAlert": True,
        "ctAutoDaily": False,
        "ctAutoFreeGift": False,
        "ctAutoOfflineClaim": False,
        "ctAutoClaimQuests": False,
        "ctAutoEquipBestPets": False,
        "ctAutoTutorial": False,
        "ctAutoChop": False,
        "ctAutoCollectMutated": False,
        "ctAutoCollectBestFruit": False,
        "ctAutoCollectFruits": False,
        "ctIncludeGiantAsMutated": True,
        "ctKeepMutatedFruits": True,
        "ctAutoFeedIncubator": False,
        "ctAutoHatchEggs": False,
        "ctAutoTrain": False,
        "ctAutoBuyAxe": False,
        "ctAutoBuyMounts": False,
        "ctAutoUpgradeGarden": False,
        "ctAutoUpgradeTrain": False,
    },
    "options": {
        "mode": "Auto Balanced",
        "storyDifficulty": "Auto Highest",
        "storyTargetMode": "Push Next Stage",
        "raidBosses": "Arsenal Horror, Siege Golem, Twin Devils",
        "raidDifficulty": "Auto Highest",
        "raidPartyMode": "Solo",
        "elemRushBosses": "Puck, Guanyin, Ifrit, Adam, Statue of God",
        "arenaTarget": "Lowest Power",
        "summonBanner": "standard",
        "summonTier": "normal",
        "summonSize": "x50",
        "targetMythicCombo": "brothers_nazarick",
        "heroMaxEquipRarity": "Any (All Rarities)",
        "gearMaxEquipRarity": "Any (All Rarities)",
        "gearUpgradeMinRarity": "Legendary+",
        "salvageUpTo": "Epic",
        "reforgeTargetGrade": "A",
        "crestMinTier": "Mythic+",
        "equipPet": "Best",
        "hatchEggType": "Both",
        "sellPetsUpTo": "Common",
        "joinGuild": "",
        "tavernQuestHours": "Every quest",
        "ramenPreferredMeal": "Auto Best",
        "redeemCodes": "",
        "auctionCategory": "All Matching",
        "auctionGearMinRarity": "Mythic Only (Keep Secret/Divine Safe)",
        "auctionPetMinRarity": "Mythic Only (Keep Secret/Divine Safe)",
        "auctionStackKinds": "mtoken, ekey, beast",
        "auctionItemFilter": "",
        "auctionDuration": "1h",
        "auctionPriceMode": "Custom Fixed Price",
        "ctPrimaryMetric": "Coins / Cash",
        "ctFruitPriority": "Mutated First -> Best Fruit",
        "ctMutatedFruitFilter": "",
        "ctRedeemCodes": "",
    },
    "tuning": {
        "waveResetAt": 0,
        "storyTargetStage": 65,
        "raidIntervalSec": 60,
        "bossRushStopAt": 0,
        "elemKeysToKeep": 0,
        "gemsToKeep": 0,
        "summonUntilPower": 87500,
        "summonBudget": 0,
        "maxGearLevel": 10,
        "maxGearStars": 5,
        "oreToKeep": 10000,
        "crestTokensToKeep": 0,
        "actionDelaySec": 1.5,
        "auctionStartPrice": 0,
        "auctionBuyoutPrice": 0,
        "auctionStackQty": 1,
        "auctionMinGemsForFee": 0,
        "ctTargetTimePoints": 500,
        "ctReportIntervalSec": 10,
        "ctStallAlertMin": 3,
        "ctTimePointsReserve": 0,
        "ctCashReserve": 0,
        "ctActionIntervalSec": 30,
        "ctFruitMaxWalkDist": 250,
        "ctWalkSpeed": 0,
    },
}
