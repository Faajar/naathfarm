-- ============================================================================
-- NaathFarm — Anime Pixel Legends Endgame Farm (Secret Team · Keep Summon Secret)
-- Supports ALL 8 Game Settings categories:
--   General & Farm Priority | Story & Wave Reset | Raid (Bosses, Difficulty, Party)
--   World Boss, Boss Rush, Elem Rush, Arena | Summon (Banners) & Team
--   Gear Upgrade/Reforge/Salvage & Crests | Pets Hatch/Fuse/Sell | Guild/Tavern/Ramen
-- Ultra-Low RAM (~44-50 MB/tab with ROVE_NO_GAME_SCRIPTS=1, ~0% CPU steady-state).
-- ============================================================================
local Players = game:GetService("Players")
local RS = game:GetService("ReplicatedStorage")
local lp = Players.LocalPlayer

-- Live Zero-Restart Hot-Reload State (single table to preserve Luau register budget)
local _HOT = {
    gen = (_G.__NAATH_GEN or 0) + 1,
    conns = {},
    persist = (type(_G.__NAATH_PERSIST) == "table") and _G.__NAATH_PERSIST or {},
    enforcer = nil,
}
_G.__NAATH_GEN = _HOT.gen
_G.__NAATH_PERSIST = _HOT.persist

local SETTINGS = _G.NAATH_SETTINGS or NAATH_SETTINGS or { features = {}, options = {}, tuning = {} }
local F = SETTINGS.features or {}
local O = SETTINGS.options or {}
local T = SETTINGS.tuning or {}
local DELAY = math.max(0.8, tonumber(T.actionDelaySec) or 1.5)

-- ============================================================================
-- ENDGAME FARM STANDALONE PRESET ENFORCEMENT (Hot-Reload Safe)
-- Same progression & farming speed as Kaitun v2, EXCEPT:
--   1. Equips strongest units INCLUDING pre-existing Secret/Divine + Best Gear & Pet
--   2. Any NEW Secret/Divine obtained from Summon (and all Secret/Divine dupes)
--      are kept untouched in the bag (never auto-equipped / never merged)!
-- ============================================================================
_HOT.enforcer = function()
    local _wasEndgameConfigured = tostring(O.mode or ""):find("Endgame") ~= nil
    O.mode = "Endgame Farm"
    F.useSecretDivine = true
    F.keepSummonedSecretInBag = true
    O.heroMaxEquipRarity = "Any (All Rarities)"
    if not _wasEndgameConfigured then
        F.autoStory = true
        F.autoHardNightmare = false
        -- Auto Summon & Banner settings are 100% controlled by the user in Game Settings -> Summon & Team!
        F.autoBestTeam = true
        F.autoLevelTeam = true
        F.autoGear = true
        F.autoUnequipAboveCap = false
        F.autoUpgradeGear = true
        F.autoLimitBreakGear = true
        F.autoReforgeGear = true
        F.autoAwaken = true
        F.autoCrest = true
        F.autoSalvage = true
        F.smartSalvageLegend = true
        F.autoPets = true
        F.autoHatchEggs = true
        F.autoFusePets = true
        F.autoSellCommonPets = true
        F.smartSellLegendPets = true
        F.keepShinyPets = true
        F.autoClaim = true
        F.autoMissions = true
        F.autoDaily = true
        F.autoOfflineClaim = true
        F.autoWorldBoss = true
        F.autoOpenWbBags = true
        F.autoRaid = true
        F.raidAutoRepeat = true
        F.autoBossRush = false
        F.autoElementalRush = false
        F.autoArena = false
        F.autoGuild = true
        F.autoGuildBoss = false
        F.autoTavern = true
        F.autoRamen = true
        F.autoBondFocus = true
        F.auto2xSpeed = true
        F.keepAutoUltsOn = true
        F.autoWaveStallReset = true
        F.autoRedeemBuiltinCodes = true
        O.storyDifficulty = "Normal"
        O.storyTargetMode = "Push Next Stage"
        O.raidBosses = "Siege Golem, Arsenal Horror, Twin Devils"
        O.raidDifficulty = "Auto Highest"
        O.gearMaxEquipRarity = "Max Mythic (Keep Secret/Divine Free)"
        O.gearUpgradeMinRarity = "Epic+"
        O.salvageUpTo = "Epic"
        O.reforgeTargetGrade = "A"
        O.crestMinTier = "Legendary+"
        O.equipPet = "Max Mythic (Keep Divine Free)"
        T.maxGearLevel = 10
        T.maxGearStars = 5
    end
end
_HOT.enforcer()


local function esc(s)
    return tostring(s or "-"):gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", " "):gsub("\r", "")
end

local function report(primary, secondary, activity, extraJson)
    if extraJson and #extraJson > 2 then
        print(string.format(
            '[TRACKSTATS] {"primary":"%s","secondary":"%s","activity":"%s","extra":%s}',
            esc(primary), esc(secondary), esc(activity), extraJson
        ))
    else
        print(string.format(
            '[TRACKSTATS] {"primary":"%s","secondary":"%s","activity":"%s"}',
            esc(primary), esc(secondary), esc(activity)
        ))
    end
end

local function logBot(msg)
    print("[LOG] [BOT] " .. tostring(msg))
end

local function serializeShort(v)
    if type(v) == "table" then
        local parts, n = {}, 0
        for k, val in pairs(v) do
            n += 1
            table.insert(parts, tostring(k) .. "=" .. tostring(val))
            if n >= 6 then break end
        end
        return "{" .. table.concat(parts, ",") .. "}"
    end
    return tostring(v)
end

local Remotes = RS:WaitForChild("Remotes", 12)
local function safeInvoke(name, ...)
    local rf = Remotes and Remotes:FindFirstChild(name)
    if not rf or not rf:IsA("RemoteFunction") then return false, "no_remote" end
    return pcall(rf.InvokeServer, rf, ...)
end
local function safeFire(name, ...)
    local re = Remotes and Remotes:FindFirstChild(name)
    if not re or not re:IsA("RemoteEvent") then return false end
    return pcall(re.FireServer, re, ...)
end

-- ============================================================================
-- OFFICIAL GAME TABLES (RS.Shared verified)
-- ============================================================================
local HERO_RARITY = {}
local function _regList(rar, csv)
    for id in string.gmatch(csv, "[^,]+") do HERO_RARITY[id] = rar end
end
_regList("Rare", "bamboo,blossom,boar,brawler,butterfly,checker,cook,hunter,marksman,namek,rctdoc,sand,scarlet,slinger,sunblade,thunder,tide,twilight")
_regList("Epic", "archer,assassin,captain,cherry,clay,cleaver,crow,diamond,firefist,flamepillar,frost,gemmaster,masked,paladin,prince,reaper,reindeer,rocket,sealer,skydragon,slayer,sniper,spirit,surgeon,swords3,titan")
_regList("Legendary", "archdevil,avenger,bald,braid,chise,curse,dragonsaint,flame,fox,goddess,golden,gunner,light,limitless,redhair,rejector,rubber,scientist,shieldhero,spiky,tyrant,valkyrie,warlord,watergod,witch,wolf")
_regList("Mythic", "antimagic,ashknight,crimsonhound,elias,firefoot,flamemask,hawk,herohunter,knight,overseer,pride,sawtooth,shadow,sorcerer,swordsman,tempest,windspirit")
_regList("Secret", "contractqueen,despair,finalmoonfang,herox,lioness,moonfang")
_regList("Divine", "soulking")

local RARITY_RANK = { Common = 1, Uncommon = 2, Rare = 3, Epic = 4, Legendary = 5, Mythic = 6, Secret = 7, Divine = 8 }
local RARITY_BY_NUM = { [1] = "Common", [2] = "Uncommon", [3] = "Rare", [4] = "Epic", [5] = "Legendary", [6] = "Mythic", [7] = "Secret", [8] = "Divine" }
local GEAR_RAR_NUM = { Common = 1, Uncommon = 2, Rare = 2, Epic = 3, Legendary = 4, Mythic = 5, Limited = 6, Secret = 7, Divine = 8 }
local PET_SELL_NUM = { Common = 1, Rare = 2, Epic = 3, Legendary = 4 }
local GRADE_RANK = { D = 1, C = 2, B = 3, A = 4, S = 5 }

local function getGearEquipMaxR()
    local pref = tostring(O.gearMaxEquipRarity or "Any (All Rarities)")
    if pref == "None" then return 0 end
    if pref:find("Epic") then return 3 end
    if pref:find("Legendary") then return 4 end
    if pref:find("Mythic") then return 5 end
    return 99
end

local function getHeroEquipMaxRank()
    local pref = tostring(O.heroMaxEquipRarity or "Any (All Rarities)")
    if pref:find("Legendary") then return RARITY_RANK.Legendary end
    if pref:find("Mythic") then return RARITY_RANK.Mythic end
    return 99
end

local function getGearUpgradeMinR()
    local pref = tostring(O.gearUpgradeMinRarity or "Legendary+")
    if pref == "Any" then return 1 end
    if pref:find("Epic") then return 3 end
    if pref:find("Mythic") then return 5 end
    return 4
end

local PET_RARITY_NUM = {
    pet_duck = 1, pet_cat = 1, pet_pup = 1, pet_hound = 1, pet_skycat = 1, pet_saw = 1, pet_twintail = 1, pet_sage = 1,
    pet_moon = 2, pet_pig = 2, pet_toad = 2,
    pet_bison = 3, pet_monkey = 3, pet_wolf = 3,
    pet_bj_fox = 4, pet_bj_ox = 4, pet_wheel = 4, pet_bj_sand = 4, pet_bj_horse = 4, pet_bj_turtle = 4,
    pet_fox = 4, pet_bj_ape = 4, pet_bj_slug = 4, pet_bj_beetle = 4, pet_bj_cat = 4,
    pet_bj_ten = 5, pet_queen = 5,
    pet_dragon = 6,
}
local PET_RAR_LABEL = { [1] = "Common", [2] = "Rare", [3] = "Epic", [4] = "Legendary", [5] = "Mythic", [6] = "Divine" }

local CREST_TIER = {
    crest_void = 6, crest_celestial = 6,
    crest_susanoo = 5, crest_sharingan = 5, crest_drums = 5, crest_dragon = 5,
    crest_phoenix = 4, crest_moon = 4, crest_twin = 4, crest_wings = 4,
    crest_frozen = 3, crest_thunder = 3, crest_fire = 3, crest_water = 3,
}

local RAID_NAME_MAP = {
    ["gun devil"] = "raid_gun", ["arsenal horror"] = "raid_gun", ["raid_gun"] = "raid_gun", ["gun"] = "raid_gun",
    ["twin devils"] = "rb_twin", ["twin"] = "rb_twin", ["rb_twin"] = "rb_twin",
    ["siege golem"] = "rb_golem", ["golem"] = "rb_golem", ["rb_golem"] = "rb_golem",
    ["flame devil"] = "rb_flame", ["flame"] = "rb_flame", ["rb_flame"] = "rb_flame",
    ["frost devil"] = "rb_frost", ["frost"] = "rb_frost", ["rb_frost"] = "rb_frost",
    ["skeleton knight"] = "rb_skull", ["skull"] = "rb_skull", ["rb_skull"] = "rb_skull",
    ["void"] = "rb_void", ["rb_void"] = "rb_void",
    ["golden sky emperor"] = "sb_gold", ["limited"] = "sb_gold", ["gold"] = "sb_gold", ["sb_gold"] = "sb_gold",
}

local RAID_DIFF_LABELS = { [1] = "Normal", [2] = "Nightmare", [3] = "Abyss" }

-- Official 2.0x / 0.5x Element Counter Tables (RS.Shared.Elements verified)
local ELEM_BEATS = { fire = "nature", nature = "water", water = "fire", light = "dark", dark = "light" }
local RAID_BOSS_ELEM = {
    raid_gun = "fire", rb_flame = "fire", rb_golem = "nature",
    rb_frost = "water", rb_twin = "dark", rb_skull = "light", rb_void = "dark", sb_gold = "light",
}
local HERO_ELEM = {
    ashknight = "light", bald = "light", despair = "light", herohunter = "light", herox = "light", knight = "light", soulking = "light",
    goddess = "light", light = "light", limitless = "light", paladin = "light", redhair = "light", rejector = "light", sealer = "light", sniper = "light", spiky = "light",
    antimagic = "dark", archdevil = "dark", avenger = "dark", curse = "dark", hawk = "dark", moonfang = "dark", overseer = "dark", shadow = "dark", shieldhero = "dark", sorcerer = "dark", swordsman = "dark", tyrant = "dark", valkyrie = "dark", warlord = "dark", wolf = "dark",
    checker = "fire", firefoot = "fire", flamemask = "fire", flamepillar = "fire", lioness = "fire", pride = "fire", sunblade = "fire",
    contractqueen = "water", crimsonhound = "water", frost = "water", namek = "water", sawtooth = "water", slayer = "water", tempest = "water", watergod = "water",
    blossom = "nature", captain = "nature", chise = "nature", elias = "nature", reindeer = "nature", windspirit = "nature",
}

local function isDarkLightElem(hid)
    local el = HERO_ELEM[tostring(hid or ""):lower()]
    return el == "dark" or el == "light"
end
-- Official Mythic/Hybrid Team-Up Combos (RS.Shared.Passives.TeamUps verified; excludes Secret/Divine)
local TEAMUP_COMBOS = {
    { a = "tempest",    b = "flamemask",  debuff = "armorbreak", bonus = 24000, name = "The Inherited Mask" },
    { a = "antimagic",  b = "windspirit", debuff = "weaken",     bonus = 24000, name = "Promise of the Wizard King" },
    { a = "hawk",       b = "swordsman",  debuff = "armorbreak", bonus = 23000, name = "Band of the Hawk" },
    { a = "firefoot",   b = "ashknight",  debuff = "slow",       bonus = 22500, name = "Brothers of the Flame" },
    { a = "sorcerer",   b = "overseer",   debuff = "tank",       bonus = 21500, name = "Supreme Being & Overseer" },
    { a = "sawtooth",   b = "crimsonhound", debuff = "bleed",    bonus = 22000, name = "Two Strays" },
    { a = "herohunter", b = "bald",       debuff = "weaken",     bonus = 16000, name = "Hero and Monster" },
    { a = "elias",      b = "chise",      debuff = "sustain",    bonus = 13000, name = "Magus and Bride" },
}
local INDEX_MILESTONES = { "own8", "own16", "own32", "own48", "own64", "own70", "own80" }

local ELEM_NAME_MAP = {
    ["puck"] = "er_puck", ["er_puck"] = "er_puck",
    ["guanyin"] = "er_guanyin", ["er_guanyin"] = "er_guanyin",
    ["ifrit"] = "er_ifrit", ["er_ifrit"] = "er_ifrit",
    ["adam"] = "er_adam", ["er_adam"] = "er_adam",
    ["statue of god"] = "er_statue", ["statue"] = "er_statue", ["er_statue"] = "er_statue",
}

local RAMEN_RECIPES = {
    { id = "parfait",   label = "Cosmic Parfait",       need = { starmilk = 4, galaxyberry = 3, starsugar = 3 } },
    { id = "dragonbun", label = "Dragon Bun",           need = { emberspice = 2, dough = 4, dragonmeat = 3 } },
    { id = "shavedice", label = "Celestial Shaved Ice", need = { blueberrysyrup = 3, starfruit = 2, icecrystal = 4 } },
    { id = "firecurry", label = "Fire Curry",           need = { rice = 3, flamepepper = 3, curryspice = 3, vegbundle = 2 } },
    { id = "sushi",     label = "Deluxe Sushi",         need = { rice = 3, salmon = 3, tuna = 3, nori = 2, roe = 2 } },
    { id = "meatbone",  label = "Meat on Bone",         need = { garlic = 2, rawmeat = 2, soyglaze = 2 } },
    { id = "ramen",     label = "Ramen",                need = { scallion = 2, pork = 2, noodle = 3 } },
    { id = "taiyaki",   label = "Taiyaki",              need = { wheat = 3, egg = 1, redbean = 2 } },
    { id = "dango",     label = "Dango",                need = { blossom = 1, matcha = 1, riceflour = 3 } },
    { id = "onigiri",   label = "Onigiri",              need = { nori = 1, plum = 1, rice = 2 } },
}

-- Verified active milestone codes with minimum Player Level requirements (total 1.4M Gems + 300K Ore + 3.5K Crest Tokens)
local BUILTIN_CODES = {
    { code = "50KCCU",  minLv = 30 },
    { code = "100KCCU", minLv = 40 },
    { code = "150KCCU", minLv = 50 },
    { code = "200KCCU", minLv = 50 },
    { code = "310KCCU", minLv = 55 },
}

-- ============================================================================
-- FULL BINARY REPLICATOR DECODER (100% full PlayerData decode with 0x10 support)
-- ============================================================================
local directData = _HOT.persist.directData
if type(directData) ~= "table" then
    directData = { _synced = false }
    _HOT.persist.directData = directData
end

local function decodeValue(buf, pos, blen, depth)
    if pos >= blen or depth > 16 then return nil, blen end
    local tag = buffer.readu8(buf, pos)
    pos += 1
    if tag == 0x00 then
        return nil, pos
    elseif tag == 0x01 then
        return false, pos
    elseif tag == 0x02 then
        return true, pos
    elseif tag == 0x03 then
        if pos + 1 > blen then return nil, blen end
        return buffer.readu8(buf, pos), pos + 1
    elseif tag == 0x04 then
        if pos + 1 > blen then return nil, blen end
        return buffer.readi8(buf, pos), pos + 1
    elseif tag == 0x05 then
        if pos + 2 > blen then return nil, blen end
        return buffer.readu16(buf, pos), pos + 2
    elseif tag == 0x06 then
        if pos + 2 > blen then return nil, blen end
        return buffer.readi16(buf, pos), pos + 2
    elseif tag == 0x07 then
        if pos + 4 > blen then return nil, blen end
        return buffer.readu32(buf, pos), pos + 4
    elseif tag == 0x08 then
        if pos + 4 > blen then return nil, blen end
        return buffer.readi32(buf, pos), pos + 4
    elseif tag == 0x09 then
        if pos + 8 > blen then return nil, blen end
        return buffer.readf64(buf, pos), pos + 8
    elseif tag == 0x0a then
        if pos + 4 > blen then return nil, blen end
        return buffer.readf32(buf, pos), pos + 4
    elseif tag == 0x0b then
        if pos + 1 > blen then return nil, blen end
        local n = buffer.readu8(buf, pos)
        pos += 1
        if pos + n > blen then return nil, blen end
        return buffer.readstring(buf, pos, n), pos + n
    elseif tag == 0x0c then
        if pos + 4 > blen then return nil, blen end
        local n = buffer.readu32(buf, pos)
        pos += 4
        if pos + n > blen then return nil, blen end
        return buffer.readstring(buf, pos, n), pos + n
    elseif tag == 0x10 then
        return {}, pos
    elseif tag == 0x11 then
        if pos + 4 > blen then return nil, blen end
        local n = buffer.readu32(buf, pos)
        pos += 4
        local arr = {}
        for i = 1, math.min(n, 4000) do
            if pos >= blen then break end
            local v
            v, pos = decodeValue(buf, pos, blen, depth + 1)
            arr[i] = v
        end
        return arr, pos
    elseif tag == 0x12 then
        if pos + 1 > blen then return nil, blen end
        local n = buffer.readu8(buf, pos)
        pos += 1
        local arr = {}
        for i = 1, n do
            if pos >= blen then break end
            local v
            v, pos = decodeValue(buf, pos, blen, depth + 1)
            arr[i] = v
        end
        return arr, pos
    elseif tag == 0x15 then
        local map = {}
        local guard = 0
        while pos < blen and guard < 6000 do
            guard += 1
            if buffer.readu8(buf, pos) == 0xff then
                pos += 1
                break
            end
            local k, v
            k, pos = decodeValue(buf, pos, blen, depth + 1)
            if pos >= blen then break end
            v, pos = decodeValue(buf, pos, blen, depth + 1)
            if k ~= nil then map[k] = v end
        end
        return map, pos
    end
    return nil, blen
end

local patchDbgCount = 0
local function applyPatchOps(root)
    if type(root) ~= "table" then return false end
    local updated = false
    for _, op in ipairs(root) do
        if type(op) == "table" then
            if op[3] == "PlayerData" and type(op[4]) == "table" then
                for k, v in pairs(op[4]) do directData[k] = v end
                directData._synced = true
                updated = true
            elseif type(op[2]) == "table" and op[2][1] == "PlayerData" and #op[2] >= 2 then
                local topKey = op[2][2]
                if patchDbgCount < 8 and (topKey == "story" or topKey == "storyHard" or topKey == "gear" or topKey == "equip") then
                    patchDbgCount += 1
                    logBot("PATCH_OP#" .. patchDbgCount .. " len=" .. #op .. " op1=" .. tostring(op[1]) .. " path=" .. table.concat(op[2], ".") .. " op3=" .. tostring(op[3]) .. " op4=" .. tostring(op[4]))
                end
                local cur = directData
                for i = 2, #op[2] - 1 do
                    local seg = op[2][i]
                    if type(cur[seg]) ~= "table" then cur[seg] = {} end
                    cur = cur[seg]
                end
                local leaf = op[2][#op[2]]
                local isMapLeaf = (leaf == "story" or leaf == "storyHard" or leaf == "storyNight" or leaf == "storyAbyss" or leaf == "gear" or leaf == "equip" or leaf == "owned" or leaf == "petBag" or leaf == "out" or leaf == "hold")
                if #op >= 4 and (type(cur[leaf]) == "table" or isMapLeaf) then
                    if type(cur[leaf]) ~= "table" then cur[leaf] = {} end
                    cur[leaf][op[3]] = op[4]
                elseif type(cur[leaf]) == "table" and isMapLeaf and type(op[3]) == "string" and op[4] == nil then
                    -- Replicator map-key deletion (trailing nil makes #op == 3 in Luau!)
                    cur[leaf][op[3]] = nil
                else
                    -- Never overwrite a known table field with a scalar index by mistake
                    if not (type(cur[leaf]) == "table" and type(op[3]) ~= "table" and isMapLeaf) then
                        cur[leaf] = op[3]
                    end
                end
                directData._synced = true
                updated = true
            end
        end
    end
    return updated
end

local function extractF64KeyFallback(rawStr, buf, key)
    local blen = buffer.len(buf)
    local sig = string.char(0x0c, #key, 0, 0, 0) .. key
    local sIdx, eIdx = string.find(rawStr, sig, 1, true)
    if not sIdx then return nil end
    if eIdx + 9 <= blen and buffer.readu8(buf, eIdx) == 0x09 then
        local val = buffer.readf64(buf, eIdx + 1)
        if val == val and val >= 0 and val < 1e15 then return val end
    end
    return nil
end

local function decodeReplicatorBuffer(buf)
    local blen = buffer.len(buf)
    if blen < 8 then return false end
    local root, _ = decodeValue(buf, 0, blen, 0)
    if applyPatchOps(root) then return true end
    local rawStr = buffer.readstring(buf, 0, blen)
    for _, k in ipairs({ "gems", "ore", "wave", "best", "level", "speed", "totalKills", "wbBags", "petEggs", "beastEggs", "eggs", "tokens", "crestTokens", "elemKeys" }) do
        local v = extractF64KeyFallback(rawStr, buf, k)
        if v ~= nil then
            directData[k] = math.floor(v + 0.5)
            directData._synced = true
        end
    end
    return directData._synced
end

_G.__NAATH_DECODE_REP = decodeReplicatorBuffer
if not _G.__NAATH_REP_BOUND then
    _G.__NAATH_REP_BOUND = true
    task.spawn(function()
        local rep = RS:WaitForChild("__ReplicatorInternal", 10)
        if rep then
            local hooked = {}
            local function hookNode(ch)
                if hooked[ch] then return end
                hooked[ch] = true
                if ch:IsA("RemoteEvent") then
                    ch.OnClientEvent:Connect(function(a1)
                        if type(a1) == "buffer" then
                            local dd = _G.__NAATH_PERSIST and _G.__NAATH_PERSIST.directData
                            local wasSynced = dd and dd._synced or false
                            local dec = _G.__NAATH_DECODE_REP
                            if type(dec) == "function" and dec(a1) and not wasSynced and dd then
                                local hCnt = 0
                                if type(dd.owned) == "table" then
                                    for _ in pairs(dd.owned) do hCnt += 1 end
                                end
                                print("[LOG] [BOT] PlayerData v2.5 Synced | gems=" .. tostring(dd.gems) .. " heroes=" .. hCnt .. " bestW=" .. tostring(dd.best))
                            end
                        end
                    end)
                end
            end
            for _, ch in ipairs(rep:GetDescendants()) do hookNode(ch) end
            rep.DescendantAdded:Connect(hookNode)
            task.wait(0.8)
            for _, ch in ipairs(rep:GetDescendants()) do
                if ch:IsA("RemoteEvent") then pcall(ch.FireServer, ch) end
            end
        end
        safeFire("Ready")
    end)
end

local function getData()
    if directData._synced then return directData end
    if type(getgc) == "function" then
        local ok, gc = pcall(getgc, true)
        if ok and type(gc) == "table" then
            for _, obj in ipairs(gc) do
                if type(obj) == "table" and rawget(obj, "story") ~= nil and rawget(obj, "gems") ~= nil and rawget(obj, "teamSlot") ~= nil then
                    return obj
                end
            end
        end
    end
    return nil
end

-- ============================================================================
-- HELPERS & TRACKSTATS SNAPSHOT
-- ============================================================================
local function countTable(t)
    if type(t) ~= "table" then return 0 end
    local n = 0
    for _ in pairs(t) do n += 1 end
    return n
end

local function getHighestCleared(tbl)
    if type(tbl) == "number" then return math.max(0, math.floor(tbl)) end
    if type(tbl) ~= "table" then return 0 end
    local best = 0
    for k, v in pairs(tbl) do
        local idx = tonumber(k)
        local ok = (type(v) == "number" and v > 0) or (v == true) or (type(v) == "table")
        if idx and ok and idx > best then best = idx end
    end
    return best
end

local function countCleared(tbl)
    if type(tbl) == "number" then return math.max(0, math.floor(tbl)) end
    if type(tbl) ~= "table" then return 0 end
    local n = 0
    for _, v in pairs(tbl) do
        if (type(v) == "number" and v > 0) or v == true then n += 1 end
    end
    return n
end

local function stageLabel(idx)
    idx = math.max(1, math.min(65, idx))
    return (math.floor((idx - 1) / 5) + 1) .. "-" .. (((idx - 1) % 5) + 1)
end

local function prettyName(raw)
    local s = tostring(raw or "")
    s = s:gsub("^eq_rd_", "Raid "):gsub("^eq_wb_", "WB "):gsub("^eq_gl_", "GL "):gsub("^eq_gb_", "GB "):gsub("^eq_ds_", "DS "):gsub("^eq_op_", "OP "):gsub("^eq_", ""):gsub("^pet_bj_", "Beast "):gsub("^pet_", ""):gsub("^crest_", "Crest ")
    s = s:gsub("_", " "):gsub("(%l)(%u)", "%1 %2")
    s = s:gsub("^%l", string.upper):gsub(" %l", string.upper)
    return s
end

local function getHeroRarity(id, entry)
    local low = tostring(id):lower()
    if HERO_RARITY[low] then return HERO_RARITY[low] end
    if type(entry) == "table" then
        if type(entry.rarity) == "string" then return entry.rarity end
        if type(entry.r) == "number" and RARITY_BY_NUM[entry.r] then return RARITY_BY_NUM[entry.r] end
    end
    return "Rare"
end

local function isSecretOrDivineHero(id)
    local r = getHeroRarity(id)
    return r == "Secret" or r == "Divine"
end

local function getCurrentPower(data)
    return math.floor(tonumber((lp and lp:GetAttribute("Power")) or (data and rawget(data, "power")) or 0) or 0)
end

-- Battle & Interactive Event Listeners
local joinedAt = os.clock()
local lastBattleEventAt = 0
local battleCount = 0
local currentActivity = "Starting v2.7"
local raidDiffCap = 3
local raidFallbackUntil = 0
local lastRaidDiffUsed = 1
local BATTLE_STATE = {
    inSpecial = false,
    untilAt = 0,
    storyRetryAfter = 0,
    storyAuto = false,
    kind = "",
    storyStage = 0,
    storyDiff = "normal",
    storyClearedBefore = 0,
    storyIsFallback = false,
    storyLossStreak = 0,
    storyFallbackUntil = 0,
    storyFallbackPower = 0,
    raidFastRequeue = false,
    requeueBusy = false,
    raidEnteredFight = false,
    raidsBefore = 0,
    raidStartedAt = 0,
    loggedPartySig = false,
    loggedBattleSig = false,
}

local function onRaidResultSignal(winFlag, reason)
    if not BATTLE_STATE.inSpecial or BATTLE_STATE.kind ~= "raid" then return end
    local elapsed = os.clock() - (BATTLE_STATE.raidStartedAt or 0)
    -- Never abort a freshly started raid (< 2.5s) due to stale Wave/Lobby/Closed events!
    if elapsed < 2.5 and reason ~= "raidWins" then return end
    if winFlag == false and lastRaidDiffUsed > 1 and lastRaidDiffUsed <= raidDiffCap then
        raidDiffCap = lastRaidDiffUsed - 1
        raidFallbackUntil = os.clock() + 1800
        logBot("Raid loss on " .. (RAID_DIFF_LABELS[lastRaidDiffUsed] or "?") .. " (" .. string.format("%.1fs", elapsed) .. ") -> auto fallback to " .. (RAID_DIFF_LABELS[raidDiffCap] or "Normal") .. " (30m)")
    elseif winFlag == true or reason == "raidWins" then
        logBot("Raid WIN (" .. (RAID_DIFF_LABELS[lastRaidDiffUsed] or "?") .. ") in " .. string.format("%.1fs", elapsed) .. " [" .. tostring(reason or "ev") .. "] -> Fast Re-Queue!")
    end
    BATTLE_STATE.inSpecial = false
    BATTLE_STATE.untilAt = 0
    BATTLE_STATE.raidEnteredFight = false
    if BATTLE_STATE.raidFastRequeue and not BATTLE_STATE.requeueBusy then
        BATTLE_STATE.requeueBusy = true
        task.spawn(function()
            -- Skip server's 5s AutoDelay by leaving immediately right after drops settle
            task.wait(0.15)
            safeInvoke("Raid", "leave")
            BATTLE_STATE.inSpecial = false
            BATTLE_STATE.untilAt = 0
            BATTLE_STATE.requeueBusy = false
        end)
    end
end

local function parseRemoteArgs(a1, a2)
    local opStr = ""
    local tbl = nil
    if type(a1) == "string" then
        opStr = a1:lower()
        if type(a2) == "table" then tbl = a2 end
    elseif type(a1) == "table" then
        tbl = a1
        opStr = tostring(a1.state or a1.op or a1.kind or a1.type or ""):lower()
    end
    return opStr, tbl
end

local partyRE = Remotes and Remotes:FindFirstChild("Party")
if partyRE and partyRE.OnClientEvent then
    table.insert(_HOT.conns, partyRE.OnClientEvent:Connect(function(a1, a2)
        if _G.__NAATH_GEN ~= _HOT.gen then return end
        local st, tbl = parseRemoteArgs(a1, a2)
        local innerSt = (type(tbl) == "table") and tostring(tbl.state or tbl.op or ""):lower() or ""
        local winVal = (type(tbl) == "table") and tbl.win or nil
        if st == "fight" or innerSt == "fight" then
            BATTLE_STATE.raidEnteredFight = true
            return
        end
        -- Ignore "closed" (that is the server echo of our own Raid("leave")!)
        if st == "closed" or innerSt == "closed" then return end
        local isEnd = (
            st == "result" or st == "end" or st == "home" or st == "vote" or st == "auto" or st == "drops" or st == "drop"
            or innerSt == "result" or innerSt == "end" or innerSt == "home" or innerSt == "vote" or innerSt == "auto"
            or ((st == "lobby" or innerSt == "lobby") and BATTLE_STATE.raidEnteredFight)
            or winVal ~= nil
            or (type(tbl) == "table" and tbl.drops ~= nil)
        )
        if isEnd and BATTLE_STATE.kind == "raid" and BATTLE_STATE.inSpecial then
            onRaidResultSignal(winVal, "party:" .. (st ~= "" and st or innerSt))
        end
    end))
end

local battleRE = Remotes and Remotes:FindFirstChild("Battle")
if battleRE and battleRE.OnClientEvent then
    table.insert(_HOT.conns, battleRE.OnClientEvent:Connect(function(a1, a2)
        if _G.__NAATH_GEN ~= _HOT.gen then return end
        lastBattleEventAt = os.clock()
        battleCount += 1
        local opStr, tbl = parseRemoteArgs(a1, a2)
        local payload = type(tbl) == "table" and tbl or {}
        local ended = (
            payload.win ~= nil or payload.done == true or payload.drops ~= nil
            or opStr == "end" or opStr == "result" or opStr == "finish" or opStr == "raid" or opStr == "drops"
        )
        if ended then
            -- ONLY treat as Raid end when payload EXPLICITLY says raid (never Infinity Wave end!)
            local isExplicitRaid = (payload.kind == "raid" or payload.mode == "raid" or payload.raid == true or opStr == "raid" or payload.drops ~= nil)
            if isExplicitRaid and BATTLE_STATE.kind == "raid" and BATTLE_STATE.inSpecial then
                onRaidResultSignal(payload.win, "battle:" .. (opStr ~= "" and opStr or "raid"))
            elseif not isExplicitRaid and BATTLE_STATE.kind ~= "raid" then
                BATTLE_STATE.inSpecial = false
                if payload.win == false and (payload.kind == "story" or payload.mode == "story" or BATTLE_STATE.kind == "story" or currentActivity:find("Story")) then
                    if not BATTLE_STATE.storyIsFallback then
                        BATTLE_STATE.storyLossStreak += 1
                        if BATTLE_STATE.storyLossStreak >= 2 then
                            BATTLE_STATE.storyFallbackUntil = os.clock() + 180
                            BATTLE_STATE.storyFallbackPower = getCurrentPower(getData())
                            logBot("Story " .. stageLabel(math.max(1, BATTLE_STATE.storyStage)) .. " kalah " .. BATTLE_STATE.storyLossStreak .. "x (Pwr " .. BATTLE_STATE.storyFallbackPower .. ") -> Smart Fallback 3m / sampai Pwr +15%")
                        else
                            BATTLE_STATE.storyRetryAfter = os.clock() + 15
                            logBot("Story " .. stageLabel(math.max(1, BATTLE_STATE.storyStage)) .. " kalah (1/2) -> retry 15s")
                        end
                    end
                end
            end
        end
        if F.autoBossRush and (opStr == "rushchoice" or payload.op == "rushchoice" or payload.rushchoice) then
            local stopAt = tonumber(T.bossRushStopAt) or 0
            local nextLvl = tonumber(payload.nextLevel or payload.idx or payload.level) or 0
            task.spawn(function()
                task.wait(0.5)
                if stopAt > 0 and nextLvl > stopAt then
                    safeInvoke("Rush", "quit")
                    logBot("Boss Rush cashout at floor " .. tostring(stopAt))
                else
                    safeInvoke("Rush", "continue")
                end
            end)
        end
        if opStr == "offer" or payload.op == "offer" or payload.offer then
            task.spawn(function()
                task.wait(0.4)
                if F.fightSecretBoss or tostring(O.mode) == "Secret Hunt" then
                    safeInvoke("Secret", "fight")
                else
                    safeInvoke("Secret", "ignore")
                end
            end)
        end
    end))
end

local KNOWN_NON_UNOPENED_KEYS = {
    owned = true, lv = true, evo = true, dupes = true, kills = true, cxp = true, bond = true,
    crests = true, equip = true, baseForm = true, skin = true, medals = true, secretTold = true,
    autoKeep = true, team = true, teams = true, erTeams = true, pbs = true, ms = true,
    quest = true, prog = true, foods = true, ingr = true, frags = true, scrolls = true,
    passOwn = true, passes = true, tshop = true, opts = true, ah = true, daily = true,
    offline = true, wb = true, rush = true, tav = true, pity = true, reforgePityR = true,
    petBag = true, petIndex = true, gear = true, mapEggs = true, story = true, storyHard = true,
    storyNight = true, storyAbyss = true, duels = true, run = true, took = true, db = true,
    codes = true, erushBeat = true, gr = true, crestSkip = true, _synced = true,
}

local UNOPENED_LOGGED_KEYS = {}
local function extractUnopenedHeroId(rawKey, requireAffix)
    if type(rawKey) ~= "string" or #rawKey == 0 then return nil end
    local low = rawKey:lower()
    if not requireAffix and HERO_RARITY[low] then return low end
    local stripped = low
        :gsub("^sc[:_]", "")
        :gsub("^lm[:_]", "")
        :gsub("^lt[:_]", "")
        :gsub("^un[:_]", "")
        :gsub("^dv[:_]", "")
        :gsub("^ch[:_]", "")
        :gsub("^char[:_]", "")
        :gsub("^unit[:_]", "")
        :gsub("^secret[:_]", "")
        :gsub("^sec[:_]", "")
        :gsub("^unopened[:_]", "")
        :gsub("^limited[:_]", "")
        :gsub("^lim[:_]", "")
        :gsub("^divine[:_]", "")
        :gsub("^div[:_]", "")
        :gsub("^bag[:_]", "")
        :gsub("^box[:_]", "")
        :gsub("^capsule[:_]", "")
        :gsub("^cap[:_]", "")
        :gsub("^s_", "")
        :gsub("^u_", "")
        :gsub("^c_", "")
        :gsub("_bag$", "")
        :gsub("_box$", "")
        :gsub("_egg$", "")
        :gsub("_unit$", "")
        :gsub("_item$", "")
        :gsub("_stack$", "")
        :gsub("_token$", "")
        :gsub("_card$", "")
        :gsub("bags?$", "")
        :gsub("units?$", "")
    if stripped ~= low and HERO_RARITY[stripped] then
        return stripped
    end
    -- Also match camelCase / flat fields like secretMoonfang, unitDespair, charHerox
    for _, pfx in ipairs({ "secret", "unit", "char", "unopened", "limited", "divine" }) do
        if low:sub(1, #pfx) == pfx and #low > #pfx then
            local tail = low:sub(#pfx + 1):gsub("^[_:%-]+", "")
            if HERO_RARITY[tail] then return tail end
        end
    end
    return nil
end

local UNOPENED_DIAG_DONE = false
local cachedPetsMod = nil
local triedPetsMod = false
local function collectUnopenedUnits(data)
    local out = {} -- hid -> { count = N, stackKey = k }
    if type(data) ~= "table" then return out end
    local function addUnit(hid, qty, srcKey)
        local n = math.floor(tonumber(qty) or 0)
        if not hid or n < 1 then return end
        local low = tostring(hid):lower()
        if not HERO_RARITY[low] then return end
        local cur = out[low]
        if not cur then
            out[low] = { count = n, stackKey = srcKey or ("char:" .. low) }
        elseif n > cur.count then
            cur.count = n
        end
        if srcKey and not UNOPENED_LOGGED_KEYS[srcKey] then
            UNOPENED_LOGGED_KEYS[srcKey] = true
            logBot("Unopened unit terdeteksi [" .. tostring(srcKey) .. "]: " .. prettyName(low) .. " x" .. tostring(n))
        end
    end

    -- 1) Official RS.Shared.Pets.UnitStacks / SecretStacks / LimitedStacks if requireable
    if not triedPetsMod then
        triedPetsMod = true
        local sh = RS:FindFirstChild("Shared")
        local pm = sh and sh:FindFirstChild("Pets")
        if pm then
            local ok, mod = pcall(require, pm)
            if ok and type(mod) == "table" then cachedPetsMod = mod end
        end
    end
    if type(cachedPetsMod) == "table" and type(cachedPetsMod.Eggs) == "function" then
        for _, listName in ipairs({ "UnitStacks", "SecretStacks", "LimitedStacks", "Stacks" }) do
            local stList = cachedPetsMod[listName]
            if type(stList) == "function" then
                local okL, resL = pcall(stList)
                stList = okL and resL or nil
            end
            if type(stList) == "table" then
                for _, entry in pairs(stList) do
                    if type(entry) == "table" and type(entry.char) == "string" and entry.key then
                        local okE, cnt = pcall(cachedPetsMod.Eggs, data, entry.key)
                        if okE and tonumber(cnt) and tonumber(cnt) > 0 then
                            addUnit(entry.char, cnt, tostring(entry.key))
                        end
                    end
                end
            end
        end
    end

    -- 2) Pure-Remote PlayerData scan (works even with ROVE_NO_GAME_SCRIPTS=1!)
    local diagHits = {}
    for k, v in pairs(data) do
        local ks = tostring(k)
        if not KNOWN_NON_UNOPENED_KEYS[ks] then
            if type(v) == "number" and v >= 1 then
                local lowK = ks:lower()
                local hid = extractUnopenedHeroId(ks, true)
                if not hid and (HERO_RARITY[lowK] == "Secret" or HERO_RARITY[lowK] == "Divine" or HERO_RARITY[lowK] == "Mythic") then
                    hid = lowK
                end
                if hid then
                    addUnit(hid, v, ks)
                elseif not UNOPENED_DIAG_DONE and (lowK:find("soul") or lowK:find("sec") or lowK:find("div") or lowK:find("unit") or lowK:find("char") or lowK:find("bag") or lowK:find("stack") or lowK:find("unopen") or lowK:find("pack")) then
                    table.insert(diagHits, ks .. "=" .. tostring(v))
                end
            elseif type(v) == "table" then
                local tblCnt = 0
                for sk, sv in pairs(v) do
                    tblCnt += 1
                    if type(sv) == "number" and sv >= 1 then
                        local hid = extractUnopenedHeroId(tostring(sk), false)
                        if hid then addUnit(hid, sv, ks .. "." .. tostring(sk)) end
                    elseif type(sv) == "table" then
                        local ch = sv.char or sv.hero or sv.unit or sv.id or sv.k
                        local hid = type(ch) == "string" and extractUnopenedHeroId(ch, false) or nil
                        if hid then
                            local cnt = tonumber(sv.n or sv.count or sv.qty or sv.amount) or 1
                            addUnit(hid, cnt, ks .. "." .. tostring(sk))
                        end
                    end
                end
                if not UNOPENED_DIAG_DONE and tblCnt > 0 then
                    local lowK = ks:lower()
                    if lowK:find("soul") or lowK:find("sec") or lowK:find("div") or lowK:find("unit") or lowK:find("char") or lowK:find("bag") or lowK:find("stack") or lowK:find("unopen") or lowK:find("pack") or lowK:find("gift") or lowK:find("inv") or lowK:find("item") or lowK:find("egg") then
                        table.insert(diagHits, ks .. "=" .. serializeShort(v))
                    end
                end
            end
        end
    end
    if not UNOPENED_DIAG_DONE and #diagHits > 0 then
        UNOPENED_DIAG_DONE = true
        logBot("Bag/Stack fields: " .. table.concat(diagHits, " | "))
    end
    return out
end

local GEMS_TRACKER = _HOT.persist.gemsTracker
if type(GEMS_TRACKER) ~= "table" then
    GEMS_TRACKER = {
        startAt = 0,
        lastGems = nil,
        earnedTotal = 0,
        samples = {},
    }
    _HOT.persist.gemsTracker = GEMS_TRACKER
end

local function pushStats(data)
    if not data then
        report("Waiting Data...", "-", currentActivity)
        return
    end
    local gems = math.floor(tonumber(rawget(data, "gems")) or 0)
    local nowCk = os.clock()
    if GEMS_TRACKER.lastGems == nil then
        GEMS_TRACKER.startAt = nowCk
        GEMS_TRACKER.lastGems = gems
    else
        local dg = gems - GEMS_TRACKER.lastGems
        if dg > 0 then
            GEMS_TRACKER.earnedTotal += dg
            table.insert(GEMS_TRACKER.samples, { t = nowCk, d = dg })
        end
        GEMS_TRACKER.lastGems = gems
    end
    -- Rolling 15-minute gross Gems/hour window (ignores Summon/Upgrade spending!)
    local winCut = nowCk - 900
    while #GEMS_TRACKER.samples > 0 and GEMS_TRACKER.samples[1].t < winCut do
        table.remove(GEMS_TRACKER.samples, 1)
    end
    local winEarned = 0
    for _, smp in ipairs(GEMS_TRACKER.samples) do
        winEarned += smp.d
    end
    local winElapsed = math.min(900, math.max(15, nowCk - GEMS_TRACKER.startAt))
    local gemsPerHour = (winEarned > 0) and math.floor((winEarned * 3600) / winElapsed) or 0
    local ore = math.floor(tonumber(rawget(data, "ore")) or 0)
    local ownedTbl = rawget(data, "owned")
    local heroesCount = countTable(ownedTbl)
    local cN = getHighestCleared(rawget(data, "story"))
    local cH = getHighestCleared(rawget(data, "storyHard"))
    local cNi = getHighestCleared(rawget(data, "storyNight"))
    local cAb = getHighestCleared(rawget(data, "storyAbyss"))
    local storyTotal = countCleared(rawget(data, "story")) + countCleared(rawget(data, "storyHard")) + countCleared(rawget(data, "storyNight")) + countCleared(rawget(data, "storyAbyss"))
    local storyTxt
    if cAb > 0 then storyTxt = "Abyss " .. stageLabel(cAb)
    elseif cNi > 0 then storyTxt = "Night " .. stageLabel(cNi)
    elseif cH > 0 then storyTxt = "Hard " .. stageLabel(cH)
    elseif cN > 0 then storyTxt = "Story " .. stageLabel(cN)
    else storyTxt = "Story 1-1" end

    local pwr = getCurrentPower(data)
    local lvl = math.floor(tonumber(rawget(data, "level") or (lp and lp:GetAttribute("Level")) or 1) or 1)
    local wave = math.floor(tonumber(rawget(data, "wave")) or 1)
    local bestWave = math.max(wave, math.floor(tonumber(rawget(data, "best")) or wave))
    local kills = math.floor(tonumber(rawget(data, "totalKills")) or 0)

    local heroParts, mythicPlus = {}, 0
    if type(ownedTbl) == "table" then
        local n = 0
        for hid, entry in pairs(ownedTbl) do
            n += 1
            local cnt = type(entry) == "number" and math.max(1, math.floor(entry)) or 1
            local rar = getHeroRarity(hid, entry)
            if rar == "Mythic" or rar == "Secret" or rar == "Divine" then mythicPlus += 1 end
            if n <= 120 then
                table.insert(heroParts, string.format('{"id":"%s","name":"%s","rarity":"%s","count":%d}', esc(hid), esc(prettyName(hid)), esc(rar), cnt))
            end
        end
    end

    local GEAR_RAR_LBL = { [1] = "Common", [2] = "Rare", [3] = "Epic", [4] = "Legendary", [5] = "Mythic", [6] = "Limited", [7] = "Secret", [8] = "Divine" }
    local gearCounts, gearRar = {}, {}
    local gt = rawget(data, "gear")
    if type(gt) == "table" then
        for _, gv in pairs(gt) do
            if type(gv) == "table" and type(gv.t) == "string" then
                gearCounts[gv.t] = (gearCounts[gv.t] or 0) + 1
                local rn = tonumber(gv.r) or 4
                gearRar[gv.t] = GEAR_RAR_LBL[rn] or RARITY_BY_NUM[rn + 1] or "Legendary"
            end
        end
    end
    local gearParts = {}
    for tid, cnt in pairs(gearCounts) do
        table.insert(gearParts, string.format('{"id":"%s","name":"%s","rarity":"%s","count":%d}', esc(tid), esc(prettyName(tid)), esc(gearRar[tid] or "Legendary"), cnt))
    end

    -- Active Equipped Units & Equipped Gear (with exact +level & wearer hero!)
    local eqHeroParts, eqGearParts = {}, {}
    local teamRaw = rawget(data, "team")
    local lvMap = rawget(data, "lv") or {}
    local evoMap = rawget(data, "evo") or {}
    local equipMap = rawget(data, "equip") or {}
    if type(teamRaw) == "table" then
        for _, hid in ipairs(teamRaw) do
            if type(hid) == "string" and #hid > 0 then
                local hEntry = type(ownedTbl) == "table" and ownedTbl[hid] or nil
                local hRar = getHeroRarity(hid, hEntry)
                local hLv = math.max(1, math.floor(tonumber(type(lvMap) == "table" and lvMap[hid] or 1) or 1))
                local hEvo = (type(evoMap) == "table" and evoMap[hid]) and true or false
                table.insert(eqHeroParts, string.format(
                    '{"id":"%s","name":"%s","rarity":"%s","lv":%d,"evo":%s}',
                    esc(hid), esc(prettyName(hid)), esc(hRar), hLv, hEvo and "true" or "false"
                ))
                local slots = type(equipMap) == "table" and equipMap[hid] or nil
                if type(slots) == "table" and type(gt) == "table" then
                    for _, gid in pairs(slots) do
                        local gv = type(gid) == "string" and gt[gid] or nil
                        if type(gv) == "table" and type(gv.t) == "string" then
                            local rn = tonumber(gv.r) or 1
                            local gRar = GEAR_RAR_LBL[rn] or "Common"
                            local gLv = math.max(0, math.floor(tonumber(gv.l) or 0))
                            local gGrade = tostring(gv.g or gv.grade or "")
                            table.insert(eqGearParts, string.format(
                                '{"id":"%s","name":"%s","rarity":"%s","lv":%d,"hero":"%s","grade":"%s"}',
                                esc(gv.t), esc(prettyName(gv.t)), esc(gRar), gLv, esc(prettyName(hid)), esc(gGrade)
                            ))
                        end
                    end
                end
            end
        end
    end

    local petParts = {}
    local pBag = rawget(data, "petBag")
    if type(pBag) == "table" then
        local pAgg = {}
        for _, pv in pairs(pBag) do
            if type(pv) == "table" and type(pv.k) == "string" then
                pAgg[pv.k] = (pAgg[pv.k] or 0) + 1
            end
        end
        for pk, cnt in pairs(pAgg) do
            local rLabel = PET_RAR_LABEL[PET_RARITY_NUM[pk] or 1] or "Common"
            table.insert(petParts, string.format('{"id":"%s","name":"%s","rarity":"%s","count":%d}', esc(pk), esc(prettyName(pk)), esc(rLabel), cnt))
        end
    end

    local itemParts = {}
    local function addItem(name, val)
        local iv = math.floor(tonumber(val) or 0)
        if iv > 0 then table.insert(itemParts, string.format('"%s":%d', esc(name), iv)) end
    end
    addItem("Ore", ore)
    addItem("Pet Eggs", rawget(data, "petEggs"))
    addItem("Beast Eggs", rawget(data, "beastEggs"))
    addItem("WB Bags", rawget(data, "wbBags"))
    addItem("Tokens", rawget(data, "tokens"))
    addItem("Crest Tokens", rawget(data, "crestTokens"))
    addItem("Elem Keys", rawget(data, "elemKeys"))
    local ingrTbl = rawget(data, "ingr")
    if type(ingrTbl) == "table" then
        for ik, iv in pairs(ingrTbl) do
            if type(iv) == "number" and iv > 0 then addItem(prettyName(ik), iv) end
        end
    end

    local unopenedParts = {}
    local unopenedMap = collectUnopenedUnits(data)
    for hid, info in pairs(unopenedMap) do
        local rar = getHeroRarity(hid)
        table.insert(unopenedParts, string.format(
            '{"id":"%s","name":"%s","rarity":"%s","count":%d}',
            esc(hid), esc(prettyName(hid)), esc(rar), math.floor(tonumber(info.count) or 1)
        ))
    end

    local aucParts = {}
    local ahTbl = rawget(data, "ah")
    local aucCd = (type(ahTbl) == "table" and tonumber(rawget(ahTbl, "cd"))) or 0
    if type(ahTbl) == "table" and type(ahTbl.out) == "table" then
        for lid, o in pairs(ahTbl.out) do
            if type(o) == "table" then
                local g = type(o.g) == "table" and o.g or {}
                local gk = tostring(g.k or "gear"):lower()
                local rawT = tostring(g.t or g.id or lid)
                local itemKind, itemId, itemName, itemRar = "Item", rawT, prettyName(rawT), "Rare"
                local itemQty = math.max(1, math.floor(tonumber(g.n) or 1))
                local itemLv = math.floor(tonumber(g.l) or 0)
                if gk == "gear" then
                    itemKind = "Gear"
                    itemId = rawT
                    itemName = prettyName(rawT)
                    local rn = tonumber(g.r) or 5
                    itemRar = GEAR_RAR_LBL[rn] or "Mythic"
                elseif gk == "pet" then
                    itemKind = "Pet"
                    itemId = rawT
                    itemName = prettyName(rawT)
                    itemRar = PET_RAR_LABEL[PET_RARITY_NUM[rawT] or 1] or "Legendary"
                else
                    local uhid = extractUnopenedHeroId(rawT, false)
                    if uhid then
                        itemKind = "Hero"
                        itemId = uhid
                        itemName = prettyName(uhid) .. " (Unopened)"
                        itemRar = getHeroRarity(uhid)
                    else
                        itemKind = "Item"
                        itemId = rawT
                        itemName = prettyName(rawT)
                        itemRar = (rawT:lower() == "mtoken") and "Mythic" or "Epic"
                    end
                end
                table.insert(aucParts, string.format(
                    '{"id":"%s","item_id":"%s","name":"%s","kind":"%s","rarity":"%s","qty":%d,"lv":%d,"start":%d,"cur":%d,"bids":%d,"buyout":%d,"exp":%d,"st":"%s"}',
                    esc(tostring(o.id or lid)),
                    esc(itemId),
                    esc(itemName),
                    esc(itemKind),
                    esc(itemRar),
                    itemQty,
                    itemLv,
                    math.floor(tonumber(o.sp or o.p) or 0),
                    math.floor(tonumber(o.cur) or 0),
                    math.floor(tonumber(o.nb) or 0),
                    math.floor(tonumber(o.bo) or 0),
                    math.floor(tonumber(o.exp) or 0),
                    esc(tostring(o.st or "open"))
                ))
            end
        end
    end

    local primaryStr = (heroesCount > 0)
        and string.format("%s | %d gems | %d heroes", storyTxt, gems, heroesCount)
        or string.format("%d gems | W%d | %d kills", gems, wave, kills)

    local extraJson = string.format(
        '{"gems":%d,"gems_per_hour":%d,"gems_earned":%d,"ore":%d,"wave":%d,"best_wave":%d,"story":%d,"kills":%d,"level":%d,"power":%d,"battles":%d,"heroes_count":%d,"mythic_plus":%d,"auction_cd":%d,"heroes":[%s],"gear":[%s],"pets":[%s],"items":{%s},"equipped_heroes":[%s],"equipped_gear":[%s],"unopened_units":[%s],"auction_listings":[%s]}',
        gems, gemsPerHour, math.floor(GEMS_TRACKER.earnedTotal), ore, wave, bestWave, storyTotal, kills, lvl, pwr, math.floor(battleCount), heroesCount, mythicPlus, math.floor(aucCd),
        table.concat(heroParts, ","),
        table.concat(gearParts, ","),
        table.concat(petParts, ","),
        table.concat(itemParts, ","),
        table.concat(eqHeroParts, ","),
        table.concat(eqGearParts, ","),
        table.concat(unopenedParts, ","),
        table.concat(aucParts, ",")
    )
    report(
        primaryStr,
        string.format("Lv.%d | Pwr %d | W%d", lvl, pwr, bestWave),
        currentActivity,
        extraJson
    )
end

-- ============================================================================
-- PARSERS FOR PRO MULTI-SELECT & DIFFICULTY OPTIONS
-- ============================================================================
local function getRaidPriorityIds()
    local raw = tostring(O.raidBosses or "Arsenal Horror, Siege Golem, Twin Devils")
    local out, seen = {}, {}
    for part in string.gmatch(raw, "[^,]+") do
        local key = part:lower():gsub("^%s+", ""):gsub("%s+$", "")
        local bid = RAID_NAME_MAP[key]
        if bid and not seen[bid] then
            seen[bid] = true
            table.insert(out, bid)
        end
    end
    if #out == 0 then out = { "raid_gun", "rb_golem", "rb_twin" } end
    return out
end

local function resolveRaidDiff(data)
    if raidFallbackUntil > 0 and os.clock() > raidFallbackUntil then
        raidDiffCap = 3
        raidFallbackUntil = 0
    end
    local pref = tostring(O.raidDifficulty or "Auto Highest"):lower()
    local wanted = 1
    if pref:find("abyss") then
        wanted = 3
    elseif pref:find("night") then
        wanted = 2
    elseif pref:find("normal") then
        wanted = 1
    else
        -- Realistic solo-safe vs co-op party thresholds (prevents 220k solo wipes in Abyss!)
        local pwr = getCurrentPower(data)
        local pMode = tostring(O.raidPartyMode or "Solo"):lower()
        local isParty = pMode:find("party") ~= nil
        if isParty then
            if pwr >= 180000 then wanted = 3 elseif pwr >= 69000 then wanted = 2 else wanted = 1 end
        else
            if pwr >= 280000 then wanted = 3 elseif pwr >= 85000 then wanted = 2 else wanted = 1 end
        end
    end
    local chosen = math.min(wanted, raidDiffCap)
    lastRaidDiffUsed = chosen
    return chosen
end

local function getElemPriorityIds()
    local raw = tostring(O.elemRushBosses or "Puck, Guanyin, Ifrit, Adam, Statue of God")
    local out, seen = {}, {}
    for part in string.gmatch(raw, "[^,]+") do
        local key = part:lower():gsub("^%s+", ""):gsub("%s+$", "")
        local bid = ELEM_NAME_MAP[key]
        if bid and not seen[bid] then
            seen[bid] = true
            table.insert(out, bid)
        end
    end
    if #out == 0 then out = { "er_puck", "er_guanyin", "er_ifrit", "er_adam", "er_statue" } end
    return out
end

local function resolveStoryTarget(data)
    local diffPref = tostring(O.storyDifficulty or "Auto Highest"):lower()
    local modePref = tostring(O.storyTargetMode or "Push Next Stage")
    local fixedStage = math.max(1, math.min(65, math.floor(tonumber(T.storyTargetStage) or 65)))

    local diffKey = "normal"
    local tblName = "story"
    if diffPref == "normal" then
        diffKey, tblName = "normal", "story"
    elseif diffPref == "hard" then
        diffKey, tblName = "hard", "storyHard"
    elseif diffPref == "nightmare" or diffPref == "night" then
        diffKey, tblName = "night", "storyNight"
    elseif diffPref == "abyss" then
        diffKey, tblName = "abyss", "storyAbyss"
    else
        -- Auto Highest
        local cN = getHighestCleared(rawget(data, "story"))
        if F.autoHardNightmare and cN >= 65 then
            local cH = getHighestCleared(rawget(data, "storyHard"))
            if cH < 65 then
                diffKey, tblName = "hard", "storyHard"
            else
                local cNi = getHighestCleared(rawget(data, "storyNight"))
                if cNi < 65 then
                    diffKey, tblName = "night", "storyNight"
                else
                    diffKey, tblName = "abyss", "storyAbyss"
                end
            end
        end
    end

    local cleared = getHighestCleared(rawget(data, tblName))
    local stageIdx = math.min(65, cleared + 1)
    if modePref == "Repeat Specific Stage" then
        stageIdx = fixedStage
    elseif modePref == "Repeat Highest Cleared" then
        stageIdx = math.max(1, cleared)
    end
    return stageIdx, diffKey
end

-- ============================================================================
-- TEAM, UPGRADES, BLACKSMITH, CRESTS, PETS, SOCIAL MODULES
-- ============================================================================
local function isEndgameMode()
    local m = tostring(O.mode or "")
    return m:find("Endgame") ~= nil
end

local function isKaitunV2Mode()
    local m = tostring(O.mode or "")
    return m:find("v2") ~= nil or m:find("Fast Power") ~= nil or m:find("Endgame") ~= nil
end

-- Tracks Secret/Divine units ALREADY owned before summoning vs NEW Secrets pulled from Summon!
-- In Endgame Farm: pre-existing Secret/Divine units ARE equipped on the team,
-- while any NEW Secret/Divine obtained from Summon (and all Secret/Divine dupes) stay untouched in the bag!
local SECRET_GUARD = _HOT.persist.secretGuard
if type(SECRET_GUARD) ~= "table" then
    SECRET_GUARD = {
        initialized = false,
        initialOwned = {},
        summonedKeepInBag = {},
    }
    _HOT.persist.secretGuard = SECRET_GUARD
end

local function snapshotInitialSecrets(data)
    if SECRET_GUARD.initialized or not data then return end
    local owned = rawget(data, "owned")
    if type(owned) ~= "table" then return end
    local pre = {}
    for hid in pairs(owned) do
        if isSecretOrDivineHero(hid) then
            local low = tostring(hid):lower()
            SECRET_GUARD.initialOwned[low] = true
            table.insert(pre, hid)
        end
    end
    SECRET_GUARD.initialized = true
    if #pre > 0 and F.useSecretDivine then
        logBot("Endgame Secret Team ready: pre-existing Secret/Divine allowed -> " .. table.concat(pre, ", "))
    end
end

local function markNewSummonedSecrets(data, rollRes)
    if F.keepSummonedSecretInBag == false then return end
    if not SECRET_GUARD.initialized then snapshotInitialSecrets(data) end
    local function flagIfNew(hid)
        if type(hid) ~= "string" or #hid == 0 then return end
        local low = hid:lower()
        if isSecretOrDivineHero(low) and not SECRET_GUARD.initialOwned[low] and not SECRET_GUARD.summonedKeepInBag[low] then
            SECRET_GUARD.summonedKeepInBag[low] = true
            logBot("SECRET BARU DARI SUMMON (" .. prettyName(low) .. ") -> di-KEEP di tas (tidak dipakai ke tim)!")
        end
    end
    -- Scan roll response table recursively for any Secret/Divine hero IDs
    local function scanRes(t, depth)
        if type(t) ~= "table" or depth > 4 then return end
        for k, v in pairs(t) do
            if type(v) == "string" then flagIfNew(v)
            elseif type(v) == "table" then scanRes(v, depth + 1) end
            if type(k) == "string" then flagIfNew(k) end
        end
    end
    if type(rollRes) == "table" then scanRes(rollRes, 0) end
    -- Also cross-check live data.owned against initial snapshot
    local owned = data and rawget(data, "owned")
    if type(owned) == "table" then
        for hid in pairs(owned) do flagIfNew(tostring(hid)) end
    end
end

local function isSummonedSecretLocked(hid)
    if F.keepSummonedSecretInBag == false then return false end
    return SECRET_GUARD.summonedKeepInBag[tostring(hid or ""):lower()] == true
end

local function scoreHero(data, hid, entry, targetBossElem)
    local rar = getHeroRarity(hid, entry)
    local rnk = RARITY_RANK[rar] or 3
    local rScore = rnk * 10000
    local lvTbl = rawget(data, "lv")
    local evoTbl = rawget(data, "evo")
    local hLv = (type(lvTbl) == "table" and tonumber(lvTbl[hid])) or 1
    local isEvo = (type(evoTbl) == "table" and evoTbl[hid] == true) and 1 or 0
    local dupes = (type(rawget(data, "dupes")) == "table" and tonumber(data.dupes[hid])) or 0
    local base = rScore + isEvo * 6000 + hLv * 80 + math.min(dupes, 50) * 15
    if isKaitunV2Mode() then
        -- Endgame Farm / Kaitun v2:
        -- Divine > Secret (when allowed!) > Mythic (Dark/Light first) > Legendary Dark/Light!
        if rnk >= RARITY_RANK.Divine then
            base += 180000
        elseif rnk == RARITY_RANK.Secret then
            base += 130000
        elseif rnk == RARITY_RANK.Mythic then
            base += 60000
            if isDarkLightElem(hid) then base += 18000 end
        elseif rnk == RARITY_RANK.Legendary and isDarkLightElem(hid) then
            base += 28000
        elseif isDarkLightElem(hid) then
            base += 6000
        end
    elseif targetBossElem then
        -- Apply official 2.0x Element Counter preference when targeting a Raid boss element
        local he = HERO_ELEM[tostring(hid):lower()]
        if he then
            if ELEM_BEATS[he] == targetBossElem then
                base = math.floor(base * 1.25)
            elseif ELEM_BEATS[targetBossElem] == he and he ~= "light" and he ~= "dark" then
                base = math.floor(base * 0.80)
            end
        end
    end
    return base
end

local function getTeamArray(data)
    local t = data and rawget(data, "team")
    if type(t) ~= "table" then return {} end
    local res = {}
    for _, v in ipairs(t) do
        if type(v) == "string" and #v > 0 then table.insert(res, v) end
    end
    return res
end

local SNIPER_TARGETS = {
    brothers_nazarick = { "firefoot", "ashknight", "sorcerer", "overseer" },
    mask_brothers     = { "tempest", "flamemask", "firefoot", "ashknight" },
    mask_nazarick     = { "tempest", "flamemask", "sorcerer", "overseer" },
    clover_brothers   = { "antimagic", "windspirit", "firefoot", "ashknight" },
    any_missing       = { "firefoot", "ashknight", "sorcerer", "overseer", "tempest", "flamemask", "pride", "knight", "shadow", "herohunter", "elias" },
}
local lastSniperHoldSig = ""

local function rollResultHasHero(res, targetId)
    if type(res) ~= "table" or not targetId then return false end
    local tgt = tostring(targetId):lower()
    local function scan(t, depth)
        if type(t) ~= "table" or depth > 3 then return false end
        for k, v in pairs(t) do
            if type(v) == "string" and v:lower() == tgt then return true end
            if type(k) == "string" and k:lower() == tgt and v == true then return true end
            if type(v) == "table" and scan(v, depth + 1) then return true end
        end
        return false
    end
    return scan(res, 0)
end

local function isHeroOwned(data, hid)
    local owned = data and rawget(data, "owned")
    if type(owned) ~= "table" then return false end
    if owned[hid] ~= nil then return true end
    local low = tostring(hid):lower()
    for k in pairs(owned) do
        if tostring(k):lower() == low then return true end
    end
    return false
end

local function countOwnedLegPlus(data)
    local owned = data and rawget(data, "owned")
    if type(owned) ~= "table" then return 0 end
    local maxRnk = F.useSecretDivine and RARITY_RANK.Divine or RARITY_RANK.Mythic
    local cnt = 0
    for hid, entry in pairs(owned) do
        local rnk = RARITY_RANK[getHeroRarity(hid, entry)] or 3
        if rnk >= RARITY_RANK.Legendary and rnk <= maxRnk and not isSummonedSecretLocked(hid) then
            cnt += 1
        end
    end
    return cnt
end

local function countOwnedDarkLightLegPlus(data)
    local owned = data and rawget(data, "owned")
    if type(owned) ~= "table" then return 0 end
    local maxRnk = F.useSecretDivine and RARITY_RANK.Divine or RARITY_RANK.Mythic
    local endgame = isEndgameMode()
    local cnt = 0
    for hid, entry in pairs(owned) do
        local rnk = RARITY_RANK[getHeroRarity(hid, entry)] or 3
        local countsForTeam = isDarkLightElem(hid) or (endgame and rnk >= RARITY_RANK.Secret)
        if rnk >= RARITY_RANK.Legendary and rnk <= maxRnk and countsForTeam and not isSummonedSecretLocked(hid) then
            cnt += 1
        end
    end
    return cnt
end

local function getTeamMinEpicGearCount(data)
    local team = getTeamArray(data)
    if #team < 4 then return 0, false end
    local gearTbl = rawget(data, "gear")
    local equipTbl = rawget(data, "equip")
    if type(gearTbl) ~= "table" or type(equipTbl) ~= "table" then return 0, false end
    local minCnt = 99
    for _, hid in ipairs(team) do
        local slots = equipTbl[hid]
        local cnt = 0
        if type(slots) == "table" then
            for _, gid in pairs(slots) do
                local gv = gearTbl[gid]
                if type(gv) == "table" and (tonumber(gv.r) or 1) >= 3 then
                    cnt += 1
                end
            end
        end
        if cnt < minCnt then minCnt = cnt end
    end
    if minCnt == 99 then minCnt = 0 end
    return minCnt, (minCnt >= 2)
end
local lastTeamSig = ""
local function syncBestTeam(data)
    if not F.autoBestTeam or not data then return end
    local owned = rawget(data, "owned")
    if type(owned) ~= "table" or countTable(owned) == 0 then return end
    local maxRank = getHeroEquipMaxRank()
    local modeStr = tostring(O.mode or "")
    local targetBossElem = nil
    if modeStr == "Raid Focus" or modeStr == "Fast Gems" then
        local rList = getRaidPriorityIds()
        if #rList == 1 then targetBossElem = RAID_BOSS_ELEM[rList[1]] end
    end
    local ranked, fallback = {}, {}
    local scoreById = {}
    local eligibleSet = {}
    if not SECRET_GUARD.initialized then snapshotInitialSecrets(data) end
    markNewSummonedSecrets(data, nil)
    for hid, entry in pairs(owned) do
        local rar = getHeroRarity(hid, entry)
        local rnk = RARITY_RANK[rar] or 3
        local sc = scoreHero(data, hid, entry, targetBossElem)
        local row = { id = hid, score = sc }
        if not isSummonedSecretLocked(hid) then
            table.insert(fallback, row)
            if rnk <= maxRank then
                table.insert(ranked, row)
                scoreById[hid] = sc
                eligibleSet[tostring(hid):lower()] = hid
            end
        end
    end
    if #ranked == 0 then
        ranked = fallback
        for _, r in ipairs(ranked) do
            scoreById[r.id] = r.score
            eligibleSet[tostring(r.id):lower()] = r.id
        end
    end
    table.sort(ranked, function(a, b) return a.score > b.score end)

    -- Combo-Aware 4-Hero Selection (prioritizes 2+2 Mythic Team-Up Combos with distinct Boss debuffs)
    local best4 = {}
    local bestComboLabel = ""
    local pool = {}
    for i = 1, math.min(14, #ranked) do table.insert(pool, ranked[i]) end
    -- Ensure eligible combo partners are included in evaluation pool
    local activePairs = {}
    for _, tu in ipairs(TEAMUP_COMBOS) do
        local idA = eligibleSet[tu.a]
        local idB = eligibleSet[tu.b]
        if idA and idB then
            table.insert(activePairs, { a = idA, b = idB, debuff = tu.debuff, bonus = tu.bonus, name = tu.name })
        end
    end
    if not isKaitunV2Mode() and #activePairs > 0 and #ranked >= 4 then
        local bestTeamScore = -1
        -- Baseline: top 4 individual heroes (plus any accidental combo bonus)
        local function eval4(ids)
            local tot = 0
            local inSet = {}
            for _, hid in ipairs(ids) do
                tot += (scoreById[hid] or 0)
                inSet[hid] = true
            end
            local debuffs = {}
            local cNames = {}
            for _, p in ipairs(activePairs) do
                if inSet[p.a] and inSet[p.b] then
                    tot += p.bonus
                    if p.debuff and not debuffs[p.debuff] then
                        debuffs[p.debuff] = true
                        tot += 4500 -- distinct boss debuff stacking bonus (e.g. Armor Break + Slow/Weaken)
                    end
                    table.insert(cNames, p.name)
                end
            end
            return tot, table.concat(cNames, " + ")
        end
        local top4 = { ranked[1].id, ranked[2].id, ranked[3].id, ranked[4].id }
        bestTeamScore, bestComboLabel = eval4(top4)
        best4 = top4
        -- Evaluate Single Combo + Top 2 Fillers
        for _, p in ipairs(activePairs) do
            local cand = { p.a, p.b }
            for _, r in ipairs(ranked) do
                if #cand >= 4 then break end
                if r.id ~= p.a and r.id ~= p.b then table.insert(cand, r.id) end
            end
            if #cand == 4 then
                local sc, lbl = eval4(cand)
                if sc > bestTeamScore then bestTeamScore = sc; best4 = cand; bestComboLabel = lbl end
            end
        end
        -- Evaluate Double Combo (2 + 2)
        for i = 1, #activePairs do
            for j = i + 1, #activePairs do
                local p1, p2 = activePairs[i], activePairs[j]
                if p1.a ~= p2.a and p1.a ~= p2.b and p1.b ~= p2.a and p1.b ~= p2.b then
                    local cand = { p1.a, p1.b, p2.a, p2.b }
                    local sc, lbl = eval4(cand)
                    if sc > bestTeamScore then bestTeamScore = sc; best4 = cand; bestComboLabel = lbl end
                end
            end
        end
    else
        for i = 1, math.min(4, #ranked) do table.insert(best4, ranked[i].id) end
    end
    local sorted = { table.unpack(best4) }
    table.sort(sorted)
    local sig = table.concat(sorted, ",")
    local cur = getTeamArray(data)
    table.sort(cur)
    if #best4 > 0 and sig ~= lastTeamSig and sig ~= table.concat(cur, ",") then
        currentActivity = "Equip Best Team"
        safeFire("SetTeam", best4)
        data.team = best4
        lastTeamSig = sig
        local cInfo = (#bestComboLabel > 0) and (" [" .. bestComboLabel .. "]") or ""
        logBot("SetTeam(maxRank=" .. tostring(maxRank) .. ")" .. cInfo .. ": " .. table.concat(best4, ","))
        task.wait(0.8)
    end
end

local function doLevelAndAwaken(data)
    local team = getTeamArray(data)
    if #team == 0 then return end
    local lvTbl = rawget(data, "lv") or {}
    local dupesTbl = rawget(data, "dupes") or {}
    local scrollsTbl = rawget(data, "scrolls") or {}
    local evoTbl = rawget(data, "evo") or {}

    if F.autoLevelTeam then
        -- Prioritize Mythic heroes in the active team first for XP Scrolls & Dupes, then active Legendaries!
        -- In Kaitun v2: Legendary (and below) units ONLY consume XP Scrolls up to Lv 60 (and stop once >= 60 or Evolved),
        -- saving all remaining XP Scrolls 100% for Mythic units!
        local kv2 = isKaitunV2Mode()
        local orderedTeam = { table.unpack(team) }
        table.sort(orderedTeam, function(a, b)
            local ra = RARITY_RANK[getHeroRarity(a)] or 3
            local rb = RARITY_RANK[getHeroRarity(b)] or 3
            if ra ~= rb then return ra > rb end
            return (tonumber(lvTbl[a]) or 1) < (tonumber(lvTbl[b]) or 1)
        end)
        for _, hid in ipairs(orderedTeam) do
            local curLv = tonumber(lvTbl[hid]) or 1
            local hRank = RARITY_RANK[getHeroRarity(hid)] or 3
            local isEvo = (evoTbl[hid] == true)
            -- Always merge Dupes on active team heroes (NEVER merge dupes on Secret/Divine when keepSummonedSecretInBag is on!)
            local allowDupeMerge = (not isSecretOrDivineHero(hid)) or (F.useSecretDivine and F.keepSummonedSecretInBag == false)
            if allowDupeMerge then
                local dCnt = tonumber(dupesTbl[hid]) or 0
                for _ = 1, math.min(dCnt, 8) do
                    local ok, res = safeInvoke("Level", "dupe", hid)
                    if ok and type(res) == "table" and res.ok == true then
                        curLv = tonumber(res.lv) or curLv
                        logBot("Level(dupe," .. hid .. ") -> Lv." .. tostring(curLv))
                        task.wait(0.25)
                    else
                        break
                    end
                end
            end
            if curLv < 100 then
                local allowScroll = (not kv2) or (hRank >= RARITY_RANK.Mythic) or (curLv < 60 and not isEvo)
                if allowScroll then
                    for _, stier in ipairs({ "l", "m", "s" }) do
                        if (tonumber(scrollsTbl[stier]) or 0) > 0 then
                            local ok, res = safeInvoke("Level", "scroll", hid, stier)
                            if ok and type(res) == "table" and res.ok == true then
                                logBot("Level(scroll," .. hid .. "," .. stier .. ") -> " .. hid)
                                task.wait(0.3)
                                break
                            end
                        end
                    end
                end
            end
        end
    end

    if F.autoAwaken then
        local kv2 = isKaitunV2Mode()
        for _, hid in ipairs(team) do
            local curLv = tonumber(lvTbl[hid]) or 1
            local lvReady = (not kv2) or (curLv >= 60)
            if lvReady and not evoTbl[hid] and (F.useSecretDivine or not isSecretOrDivineHero(hid)) then
                local ok, res = safeInvoke("Evolve", hid)
                if ok and type(res) == "table" and res.ok == true then
                    logBot("Evolve/Awaken(" .. hid .. ", Lv." .. tostring(curLv) .. ") OK!")
                    task.wait(0.4)
                end
            end
        end
    end
end

local function scoreGear(gv)
    if type(gv) ~= "table" then return 0 end
    local r = tonumber(gv.r) or 1
    local l = tonumber(gv.l) or 1
    local statSum = 0
    if type(gv.s) == "table" then
        for _, sv in pairs(gv.s) do
            if type(sv) == "number" then statSum += sv end
        end
    end
    local tid = tostring(gv.t or ""):lower()
    -- Prefer Raid Boss set gear (especially Siege Golem set!) over plain Story gear of the same rarity
    local setBonus = (tid:find("golem") or tid:find("eq_gl_")) and 2500 or ((tid:find("eq_rd_") or tid:find("raid") or tid:find("twin") or tid:find("wb")) and 1200 or 0)
    return r * 10000 + setBonus + l * 100 + statSum * 10
end

local reforgedDoneCache = {}
local function doGearAndBlacksmith(data)
    local gearTbl = rawget(data, "gear")
    if type(gearTbl) ~= "table" then return end
    local equipTbl = rawget(data, "equip") or {}
    local wornSet, wornList = {}, {}
    for _, slots in pairs(equipTbl) do
        if type(slots) == "table" then
            for _, gid in pairs(slots) do
                if type(gid) == "string" and not wornSet[gid] then
                    wornSet[gid] = true
                    table.insert(wornList, gid)
                end
            end
        end
    end

    local gearCap = getGearEquipMaxR()

    -- 0) Auto-unequip gear above gearMaxEquipRarity (frees Secret/Divine/Mythic gear for Auto-Trade!)
    if F.autoUnequipAboveCap ~= false and gearCap < 99 then
        for hid, slots in pairs(equipTbl) do
            if type(slots) == "table" then
                for slotKey, gid in pairs(slots) do
                    local gv = type(gid) == "string" and gearTbl[gid] or nil
                    if type(gv) == "table" and (tonumber(gv.r) or 1) > gearCap then
                        local ok, res = safeInvoke("Gear", "unequip", hid, slotKey)
                        if not (ok and type(res) == "table" and res.ok == true) then
                            ok, res = safeInvoke("Gear", "unequip", gid)
                        end
                        if ok and type(res) == "table" and res.ok == true then
                            wornSet[gid] = nil
                            slots[slotKey] = nil
                            logBot("Gear unequip above cap(" .. tostring(gearCap) .. "): " .. gid .. " from " .. tostring(hid))
                            task.wait(0.3)
                        end
                    end
                end
            end
        end
    end

    -- 1) Equip best allowed unequipped gear (r <= gearCap) into empty slots or swap weaker worn gear
    -- Supports official Gear("equip", hid, slotIdx, gid) + fallbacks and enforces SameNameSlot rule!
    if F.autoGear and gearCap > 0 then
        local team = getTeamArray(data)
        local ranked = {}
        for gid, gv in pairs(gearTbl) do
            if type(gv) == "table" and not wornSet[gid] and (tonumber(gv.r) or 1) <= gearCap then
                table.insert(ranked, { id = gid, t = tostring(gv.t or ""), score = scoreGear(gv), r = tonumber(gv.r) or 1 })
            end
        end
        table.sort(ranked, function(a, b) return a.score > b.score end)

        local function tryEquipGear(hid, slotIdx, gid)
            local ok, res = safeInvoke("Gear", "equip", hid, slotIdx, gid)
            if ok and type(res) == "table" and res.ok == true then return true, res end
            ok, res = safeInvoke("Gear", "equip", hid, gid, slotIdx)
            if ok and type(res) == "table" and res.ok == true then return true, res end
            ok, res = safeInvoke("Gear", "equip", hid, gid)
            if ok and type(res) == "table" and res.ok == true then return true, res end
            ok, res = safeInvoke("Gear", "equip", gid, hid, slotIdx)
            if ok and type(res) == "table" and res.ok == true then return true, res end
            ok, res = safeInvoke("Gear", "equip", gid, hid)
            if ok and type(res) == "table" and res.ok == true then return true, res end
            return false, res
        end

        local function heroHasTemplate(slots, tmpl, ignoreSlot)
            if #tmpl == 0 then return false end
            for sk, gid in pairs(slots) do
                if sk ~= ignoreSlot and type(gid) == "string" then
                    local gv = gearTbl[gid]
                    if type(gv) == "table" and tostring(gv.t or "") == tmpl then
                        return true
                    end
                end
            end
            return false
        end

        local equipErrLogged = false
        for _, hid in ipairs(team) do
            if type(equipTbl[hid]) ~= "table" then equipTbl[hid] = {} end
            local slots = equipTbl[hid]
            -- Fill up to 2 empty slots per hero in one pass
            for slotIdx = 1, 2 do
                local curGid = slots[slotIdx] or slots[tostring(slotIdx)]
                if type(curGid) ~= "string" or not gearTbl[curGid] then
                    local chosenIdx = nil
                    for idx, cand in ipairs(ranked) do
                        if not wornSet[cand.id] and not heroHasTemplate(slots, cand.t, slotIdx) then
                            chosenIdx = idx
                            break
                        end
                    end
                    if chosenIdx then
                        local cand = ranked[chosenIdx]
                        local ok, res = tryEquipGear(hid, slotIdx, cand.id)
                        if ok then
                            wornSet[cand.id] = true
                            slots[slotIdx] = cand.id
                            table.insert(wornList, cand.id)
                            logBot("Gear equip " .. cand.id .. " (r=" .. tostring(cand.r) .. ", slot=" .. slotIdx .. ") -> " .. hid)
                            task.wait(0.25)
                        elseif not equipErrLogged then
                            equipErrLogged = true
                            logBot("Gear equip failed (" .. hid .. ", slot=" .. slotIdx .. ", " .. cand.id .. ") -> " .. serializeShort(res))
                        end
                    end
                end
            end

            -- Both 2 slots filled: swap weakest worn piece if we have a stronger allowed unequipped piece
            local weakSlot, weakGid, weakScore = nil, nil, 9e18
            for slotIdx = 1, 2 do
                local gid = slots[slotIdx] or slots[tostring(slotIdx)]
                if type(gid) == "string" and gearTbl[gid] then
                    local sc = scoreGear(gearTbl[gid])
                    if sc < weakScore then weakScore = sc; weakSlot = slotIdx; weakGid = gid end
                end
            end
            if weakGid and weakSlot then
                for _, cand in ipairs(ranked) do
                    if not wornSet[cand.id] and cand.score > weakScore + 500 and not heroHasTemplate(slots, cand.t, weakSlot) then
                        local ok, res = tryEquipGear(hid, weakSlot, cand.id)
                        if not ok then
                            safeInvoke("Gear", "unequip", hid, weakSlot)
                            task.wait(0.2)
                            ok, res = tryEquipGear(hid, weakSlot, cand.id)
                        end
                        if ok then
                            wornSet[cand.id] = true
                            wornSet[weakGid] = nil
                            slots[weakSlot] = cand.id
                            table.insert(wornList, cand.id)
                            logBot("Gear swap " .. cand.id .. " (r=" .. tostring(cand.r) .. ") over " .. tostring(weakGid) .. " -> " .. hid)
                            task.wait(0.25)
                        end
                        break
                    end
                end
            end
        end
    end

    -- 1.5) Reforge worn Legendary+ gear FIRST up to target grade (default >= A) via official Equip.Grade + autoreforge!
    local kv2 = isKaitunV2Mode()
    local has4DL = (not kv2) or (countOwnedDarkLightLegPlus(data) >= 4)
    local ore = tonumber(rawget(data, "ore")) or 0
    local oreKeep = tonumber(T.oreToKeep) or 10000
    local gems = tonumber(rawget(data, "gems")) or 0
    local gemsKeep = tonumber(T.gemsToKeep) or 0
    local minUpR = getGearUpgradeMinR()
    local maxLv = math.max(1, math.floor(tonumber(T.maxGearLevel) or 10))

    if F.autoReforgeGear and has4DL and ore > oreKeep + 2000 then
        local targetGrade = tostring(O.reforgeTargetGrade or "A"):upper()
        local targetRank = GRADE_RANK[targetGrade] or 4
        -- Reforge Epic+ (r >= 3) in Kaitun v2 (once 4 Dark/Light Legend+ owned) & Legendary+ (r >= 4) otherwise
        local refMinR = kv2 and math.max(minUpR, 3) or math.max(minUpR, 4)
        for _, gid in ipairs(wornList) do
            local gv = gearTbl[gid]
            local gr = type(gv) == "table" and (tonumber(gv.r) or 1) or 0
            local cacheKey = tostring(gid) .. ":" .. targetGrade
            if type(gv) == "table" and gr >= refMinR and gr <= gearCap and not reforgedDoneCache[cacheKey] then
                local curLetter = type(gv.grade) == "string" and gv.grade:upper() or nil
                local curGradeRank = (curLetter and GRADE_RANK[curLetter]) or 0
                if curGradeRank >= targetRank then
                    reforgedDoneCache[cacheKey] = true
                else
                    -- Pure-Remote server Auto-Reforge: Gear("autoreforge", gid, "A") — zero require() RAM overhead!
                    local ok, res = safeInvoke("Gear", "autoreforge", gid, targetGrade)
                    if ok and type(res) == "table" and res.ok == true then
                        reforgedDoneCache[cacheKey] = true
                        logBot("Gear autoreforge(" .. gid .. " -> >=" .. targetGrade .. ") OK: " .. serializeShort(res))
                        task.wait(0.4)
                    else
                        local rmsg = (type(res) == "table" and res.msg) and tostring(res.msg):lower() or ""
                        if rmsg:find("already") or rmsg:find("reach") or rmsg:find("max") or rmsg:find("target") or rmsg:find("grade") then
                            reforgedDoneCache[cacheKey] = true
                        else
                            -- Fallback: single reforge roll -> take if better, keep otherwise
                            local rok, rres = safeInvoke("Gear", "reforge", gid)
                            if rok and type(rres) == "table" and rres.ok == true then
                                if rres.better == true then
                                    safeInvoke("Gear", "take")
                                    logBot("Gear reforge(" .. gid .. ") took better roll")
                                else
                                    safeInvoke("Gear", "keep")
                                end
                                task.wait(0.35)
                            end
                        end
                    end
                    break
                end
            end
        end
    end

    -- 2) Balanced Upgrade of worn gear (Lv 1-5 uses Gems/DM; after Dupe Limit Break continues +6 -> +10!)
    -- In Kaitun v2:
    --   - Before 4 Dark/Light Legend+: hold gear upgrades so 100% of early Gems go into getting 4 Dark/Light Legendaries first!
    --   - Once 4 Dark/Light Legend+ owned: upgrade Epic (r=3) & Legendary+ (r>=4) up to current cap (+5 base, +6..+10 after Dupe Break)!
    if F.autoUpgradeGear and has4DL and (gems > gemsKeep or ore > oreKeep) then
        local upCands = {}
        for _, gid in ipairs(wornList) do
            local gv = gearTbl[gid]
            local gr = type(gv) == "table" and (tonumber(gv.r) or 1) or 0
            local gl = type(gv) == "table" and (tonumber(gv.l) or 0) or 999
            local gst = type(gv) == "table" and (tonumber(gv.b or gv.brk or gv.st or gv.stars or 0) or 0) or 0
            local pieceMaxLv = math.min(maxLv, 5 + gst)
            if type(gv) == "table" and gl < pieceMaxLv and gr >= minUpR and gr <= gearCap then
                table.insert(upCands, { id = gid, l = gl, r = gr })
            end
        end
        table.sort(upCands, function(a, b)
            if a.l ~= b.l then return a.l < b.l end
            return a.r > b.r
        end)
        local upgraded = 0
        for _, cand in ipairs(upCands) do
            local ok, res = safeInvoke("Gear", "upgrade", cand.id)
            if ok and type(res) == "table" and res.ok == true then
                local newLv = tonumber(res.l) or (cand.l + 1)
                if type(gearTbl[cand.id]) == "table" then
                    gearTbl[cand.id].l = newLv
                end
                logBot("Gear upgrade " .. cand.id .. " (r=" .. tostring(cand.r) .. ") -> +" .. tostring(newLv))
                upgraded += 1
                task.wait(0.25)
                if upgraded >= 5 then break end
            else
                break
            end
        end
    end

    -- 2b) Auto Limit Break worn Epic+ (in Kaitun v2) / Legendary+ gear using matching unworn Dupe (+5 -> +10, costs 0 Gems!)
    if F.autoLimitBreakGear ~= false and has4DL and ore > oreKeep then
        local maxStars = math.max(1, math.floor(tonumber(T.maxGearStars) or 5))
        local lbMinR = kv2 and math.max(minUpR, 3) or math.max(minUpR, 4)
        local lbCands = {}
        for _, gid in ipairs(wornList) do
            local gv = gearTbl[gid]
            if type(gv) == "table" then
                local gr = tonumber(gv.r) or 1
                local gl = tonumber(gv.l) or 0
                local gst = tonumber(gv.b or gv.brk or gv.st or gv.stars or 0) or 0
                local gCapNow = 5 + gst
                -- Trigger Limit Break when piece hits its current cap (>=5) and is still below maxLv (+10) & maxStars
                if gr >= lbMinR and gr <= gearCap and gl >= 5 and gl >= gCapNow and gl < maxLv and gst < maxStars then
                    -- Find an unworn, unlocked matching dupe gear (same template & same rarity)
                    local dupeId = nil
                    for did, dv in pairs(gearTbl) do
                        if did ~= gid and not wornSet[did] and type(dv) == "table" and not dv.lk then
                            if dv.t == gv.t and (tonumber(dv.r) or 1) == gr then
                                dupeId = did
                                break
                            end
                        end
                    end
                    if dupeId then
                        table.insert(lbCands, { id = gid, dupe = dupeId, st = gst, l = gl, r = gr })
                    end
                end
            end
        end
        table.sort(lbCands, function(a, b)
            if a.l ~= b.l then return a.l < b.l end
            return a.r > b.r
        end)
        if #lbCands > 0 then
            local cand = lbCands[1]
            local ok, res = safeInvoke("Gear", "break", cand.id, cand.dupe)
            if not (ok and type(res) == "table" and res.ok == true) then
                ok, res = safeInvoke("Gear", "break", cand.id)
            end
            if not (ok and type(res) == "table" and res.ok == true) then
                ok, res = safeInvoke("Gear", "star", cand.id, cand.dupe)
            end
            if not (ok and type(res) == "table" and res.ok == true) then
                ok, res = safeInvoke("Gear", "star", cand.id)
            end
            if ok and type(res) == "table" and res.ok == true then
                wornSet[cand.dupe] = true -- mark consumed dupe so salvage won't touch it
                logBot("Gear Limit Break " .. cand.id .. " (dupe=" .. tostring(cand.dupe) .. ") -> cap +" .. tostring(math.min(maxLv, cand.l + 1)))
                task.wait(0.3)
            end
        end
    end

    -- 4) Bulk Salvage low-rarity unequipped gear
    -- Protects Epic/Legendary gear while team slots are empty or unmaxed!
    -- Escalates to <=Legendary ONLY once all 8 worn slots hit +10 (or bag >= 98 AND all 8 slots already filled)!
    if F.autoSalvage then
        local maxRarName = tostring(O.salvageUpTo or "Epic")
        local maxRar = GEAR_RAR_NUM[maxRarName] or 3
        local totalBag = countTable(gearTbl)
        local team = getTeamArray(data)
        local teamSlotsNeeded = math.max(2, #team * 2)
        local totalWornSlots = 0
        local wornLegMaxed = 0
        for _, hid in ipairs(team) do
            local slots = equipTbl[hid]
            if type(slots) == "table" then
                for _, gid in pairs(slots) do
                    local gv = gearTbl[gid]
                    if type(gv) == "table" then
                        totalWornSlots += 1
                        if (tonumber(gv.r) or 1) >= 4 and (tonumber(gv.l) or 0) >= maxLv then
                            wornLegMaxed += 1
                        end
                    end
                end
            end
        end

        local _, has2Each = getTeamMinEpicGearCount(data)
        if kv2 and maxRar >= 3 then
            local hasUnmaxedEpic = false
            for _, gid in ipairs(wornList) do
                local gv = gearTbl[gid]
                if type(gv) == "table" and (tonumber(gv.r) or 1) == 3 and (tonumber(gv.l) or 0) < maxLv then
                    hasUnmaxedEpic = true
                    break
                end
            end
            -- Protect Epic gear whenever team still lacks 2 Epic+/unit OR wears unmaxed Epics (only salvage <= Rare first!)
            if (not has2Each or hasUnmaxedEpic) then
                maxRar = 2
                maxRarName = "Rare (Keeping Epic+)"
            end
        end

        -- Never escalate to <= Legendary while team hasn't filled all 8 slots or still needs 2 Epic+/unit!
        if F.smartSalvageLegend ~= false and maxRar < 4 then
            if wornLegMaxed >= teamSlotsNeeded then
                maxRar = 4
                maxRarName = "Legendary (Smart +10)"
            elseif totalBag >= 98 and totalWornSlots >= teamSlotsNeeded and (not kv2 or has2Each) then
                maxRar = 4
                maxRarName = "Legendary (Bag Full)"
            end
        end

        local function countSalvageable(capR)
            local n = 0
            for gid, gv in pairs(gearTbl) do
                if type(gv) == "table" and not wornSet[gid] and not gv.lk then
                    if (tonumber(gv.r) or 1) <= capR then n += 1 end
                end
            end
            return n
        end

        local toSalvage = countSalvageable(maxRar)
        -- Emergency step-up: if bag >= 92 and 0 Rare/Common left to free space, allow salvaging excess Epic (never Legendary!)
        if toSalvage == 0 and totalBag >= 92 and maxRar < 3 then
            maxRar = 3
            maxRarName = "Epic (Bag Emergency)"
            toSalvage = countSalvageable(maxRar)
        end

        local minBatch = totalBag >= 85 and 1 or 5
        if toSalvage >= minBatch then
            local ok, res = safeInvoke("Gear", "salvageall", maxRar)
            if ok and type(res) == "table" and res.ok == true then
                -- Immediately prune locally salvaged gear from directData.gear cache so totalBag stays accurate!
                local pruned = 0
                for gid, gv in pairs(gearTbl) do
                    if type(gv) == "table" and not wornSet[gid] and not gv.lk and (tonumber(gv.r) or 1) <= maxRar then
                        gearTbl[gid] = nil
                        pruned += 1
                    end
                end
                logBot("Gear salvageall(<=" .. maxRarName .. ", bag=" .. totalBag .. ", pruned=" .. pruned .. ") -> " .. serializeShort(res))
            end
        end
    end
end

local function doCrest(data)
    if not F.autoCrest then return end
    local tokens = tonumber(rawget(data, "crestTokens")) or 0
    local keep = tonumber(T.crestTokensToKeep) or 0
    if tokens - keep < 10 then return end
    local tierPref = tostring(O.crestMinTier or "Mythic+")
    local targetTier = tierPref:find("Void") and 6 or (tierPref:find("Mythic") and 5 or 4)
    local team = getTeamArray(data)
    local crestsTbl = rawget(data, "crests") or {}
    for _, hid in ipairs(team) do
        local curCrest = crestsTbl[hid]
        local curTier = curCrest and (CREST_TIER[curCrest] or 2) or 0
        if curTier < targetTier then
            local ok, res = safeInvoke("Crest", "roll", hid)
            if ok and type(res) == "table" and res.ok == true then
                local newId = res.id or res.crest
                local newTier = newId and (CREST_TIER[newId] or 2) or 0
                if newTier > curTier then
                    safeInvoke("Crest", "replace")
                    logBot("Crest(" .. hid .. ") -> " .. tostring(newId))
                else
                    safeInvoke("Crest", "keep")
                end
                task.wait(0.35)
                break
            end
        end
    end
end

local function doPets(data)
    if F.autoHatchEggs then
        local eggPref = tostring(O.hatchEggType or "Both")
        local pEggs = tonumber(rawget(data, "petEggs")) or 0
        local bEggs = tonumber(rawget(data, "beastEggs")) or 0
        if (eggPref == "Both" or eggPref == "Pet Eggs Only") and pEggs > 0 then
            local batch = pEggs >= 10 and 10 or 1
            local ok, res = safeInvoke("Pet", "hatch", "egg", batch)
            if not (ok and type(res) == "table" and res.ok == true) then
                ok, res = safeInvoke("Pet", "hatch", batch)
            end
            if ok and type(res) == "table" and res.ok == true then
                logBot("Hatched " .. batch .. " Pet Eggs")
                task.wait(0.45)
            end
        elseif (eggPref == "Both" or eggPref == "Beast Eggs Only") and bEggs > 0 then
            local ok, res = safeInvoke("Pet", "hatch", "beast", 1)
            if ok and type(res) == "table" and res.ok == true then
                logBot("Hatched Beast Egg")
                task.wait(0.45)
            end
        end
    end

    local pBag = rawget(data, "petBag")
    if type(pBag) ~= "table" then return end
    local curPetId = rawget(data, "petId")

    if F.autoPets then
        local pref = tostring(O.equipPet or "Best")
        if pref == "None" then
            if curPetId and #tostring(curPetId) > 0 then safeInvoke("Pet", "unequip") end
        else
            local maxPetR = pref:find("Epic") and 3 or ((pref == "No Divine" or pref:find("Mythic")) and 5 or 99)
            local bestId, bestScore = nil, -1
            for pid, pv in pairs(pBag) do
                if type(pv) == "table" and type(pv.k) == "string" then
                    local r = PET_RARITY_NUM[pv.k] or 1
                    local isShiny = (tonumber(pv.sh) or 0) > 0
                    -- In "Max Epic" trade-safe mode, also leave Shiny pets free for Auto-Trade!
                    if r <= maxPetR and not (maxPetR <= 3 and isShiny) then
                        local sc = r * 1000 + (tonumber(pv.sh) or 0) * 150 + (tonumber(pv.st) or 0) * 80
                        if sc > bestScore then bestScore = sc; bestId = pid end
                    end
                end
            end
            if bestId and bestId ~= curPetId then
                local ok, res = safeInvoke("Pet", "equip", bestId)
                if ok and type(res) == "table" and res.ok == true then
                    logBot("Pet equip -> " .. bestId)
                    curPetId = bestId
                    task.wait(0.35)
                end
            elseif not bestId and curPetId and maxPetR < 99 then
                -- Current pet exceeds cap; unequip it so Auto-Trade can sweep it
                local curPv = pBag[curPetId]
                local curR = (type(curPv) == "table" and PET_RARITY_NUM[curPv.k]) or 1
                if curR > maxPetR then
                    safeInvoke("Pet", "unequip")
                    logBot("Pet unequip above cap -> " .. tostring(curPetId))
                    curPetId = ""
                end
            end
        end
    end

    local curPetPv = curPetId and pBag[curPetId]
    local curPetR = (type(curPetPv) == "table" and type(curPetPv.k) == "string" and (PET_RARITY_NUM[curPetPv.k] or 1)) or 0
    local hasMythicEquipped = curPetR >= 5

    if F.autoFusePets then
        local fuseMinR = (F.smartSellLegendPets and hasMythicEquipped) and 5 or 4
        local byKind = {}
        for pid, pv in pairs(pBag) do
            if type(pv) == "table" and type(pv.k) == "string" and (PET_RARITY_NUM[pv.k] or 1) >= fuseMinR then
                byKind[pv.k] = byKind[pv.k] or {}
                table.insert(byKind[pv.k], pid)
            end
        end
        for _, ids in pairs(byKind) do
            if #ids >= 2 then
                local mainId = ids[1]
                for _, cand in ipairs(ids) do if cand == curPetId then mainId = cand end end
                local ok, res = safeInvoke("Pet", "fuse", mainId)
                if ok and type(res) == "table" and res.ok == true then
                    logBot("Pet fuse(" .. mainId .. ") -> " .. tostring(res.stars or "?") .. "*")
                    task.wait(0.35)
                end
                break
            end
        end
    end

    if F.autoSellCommonPets then
        local maxRar = PET_SELL_NUM[tostring(O.sellPetsUpTo or "Common")] or 1
        local sellLabel = tostring(O.sellPetsUpTo or "Common")
        local aucSellingPets = (F.autoAuctionList == true) and (tostring(O.auctionCategory or ""):find("Pet") ~= nil or tostring(O.auctionCategory or "") == "All Eligible")
        if F.smartSellLegendPets and hasMythicEquipped and maxRar < 4 and not aucSellingPets then
            maxRar = 4
            sellLabel = "Legendary (Smart — Mythic Equipped)"
        end
        if aucSellingPets and maxRar >= 4 then
            maxRar = 3
            sellLabel = "Epic (Keeping Legend+ for Auction)"
        end
        local keepShiny = (F.keepShinyPets ~= false)
        local sellIds = {}
        for pid, pv in pairs(pBag) do
            if pid ~= curPetId and type(pv) == "table" and type(pv.k) == "string" and not pv.lk then
                local r = PET_RARITY_NUM[pv.k] or 1
                local isShiny = (tonumber(pv.sh) or 0) > 0
                if r <= maxRar and not (keepShiny and isShiny) then
                    table.insert(sellIds, pid)
                    if #sellIds >= 40 then break end
                end
            end
        end
        local minBatch = (maxRar >= 4 and hasMythicEquipped) and 1 or 5
        if #sellIds >= minBatch then
            local ok, res = safeInvoke("Pet", "sellmany", sellIds)
            if ok and type(res) == "table" and res.ok == true then
                logBot("Sold " .. #sellIds .. " pets (<=" .. sellLabel .. ")")
            end
        end
    end
end

local AUC_CFG = {
    gearPrice = { [5] = { 2000, 500000 }, [6] = { 10000, 2000000 }, [7] = { 50000, 5000000 }, [8] = { 50000, 5000000 } },
    petPrice = { [1] = { 50, 20000 }, [2] = { 200, 50000 }, [3] = { 1000, 200000 }, [4] = { 5000, 1000000 }, [5] = { 50000, 5000000 }, [6] = { 100000, 5000000 } },
    stackPrice = {
        beast = { 500, 200000 }, captoken = { 500, 100000 }, egg = { 50, 50000 },
        ekey = { 1000, 200000 }, lootbag = { 200, 100000 }, mtoken = { 5000, 1000000 }, wbbag = { 200, 100000 },
    },
    unitPrice = { 100000, 5000000 },
    fskinPrice = { 5000, 2000000 },
    otherPrice = { 100, 100000 },
    fees = { low = 500, mythic = 2500, limited = 5000, secret = 10000, unit = 25000 },
    hoursMap = { ["15m"] = 0.25, ["30m"] = 0.5, ["1h"] = 1, ["2h"] = 2 },
    maxPrice = 1000000000000,
    minLevel = 50,
}

local AUC_STATE = _HOT.persist.aucState
if type(AUC_STATE) ~= "table" then
    AUC_STATE = {
        lastClaimAt = 0,
        lastMineAt = 0,
        lastListAt = 0,
        lastSkipSig = "",
        cooldownUntil = 0,
        snipingFull = false,
        snipeTries = 0,
        waitStreak = 0,
    }
    _HOT.persist.aucState = AUC_STATE
else
    AUC_STATE.lastSkipSig = ""
    AUC_STATE.waitStreak = 0
    AUC_STATE.snipeTries = 0
    AUC_STATE.snipingFull = false
    AUC_STATE.lastClaimAt = 0
    AUC_STATE.cooldownUntil = 0
    AUC_STATE.diagDone = false
end

local function doAuctionHouse(data)
    if not data then return end
    local wantList = (F.autoAuctionList == true)
    local wantMail = (F.autoAuctionClaimMail ~= false) and wantList
    local ahPre = rawget(data, "ah")
    local hasActiveListings = (type(ahPre) == "table" and type(ahPre.out) == "table" and countTable(ahPre.out) > 0)
    -- Even when auto-list is OFF, periodically refresh Auction("mine") if the account has manual active listings!
    if not wantList and not wantMail then
        if hasActiveListings and (os.clock() - AUC_STATE.lastMineAt >= 120) then
            AUC_STATE.lastMineAt = os.clock()
            safeInvoke("Auction", "mine")
        end
        return
    end

    local curLv = math.floor(tonumber(rawget(data, "level") or (lp and lp:GetAttribute("Level")) or 1) or 1)
    if curLv < AUC_CFG.minLevel then
        if AUC_STATE.lastSkipSig ~= "lv" then
            AUC_STATE.lastSkipSig = "lv"
            logBot("Auction Auto-List menunggu Player Lv." .. tostring(AUC_CFG.minLevel) .. " (sekarang Lv." .. tostring(curLv) .. ")")
        end
        return
    end

    local now = os.clock()

    -- 1) Auto-Claim Auction Mail (run on its own tick & wait 4s before any list call so server never says "Wait a moment"!)
    if wantMail and (now - AUC_STATE.lastClaimAt >= 180) and not AUC_STATE.snipingFull then
        AUC_STATE.lastClaimAt = now
        local ok, res = safeInvoke("Auction", "claim", "all")
        if ok and type(res) == "table" and res.ok == true then
            local g = tonumber(res.gems) or 0
            local n = (type(res.things) == "table") and #res.things or (tonumber(res.n) or 0)
            if g > 0 or n > 0 then
                logBot("Auction Mail claimed: +" .. tostring(g) .. " Gems, " .. tostring(n) .. " item(s)")
            end
        end
        AUC_STATE.cooldownUntil = math.max(AUC_STATE.cooldownUntil, now + 4)
        return
    end

    if not wantList then return end
    local minGap = (AUC_STATE.snipingFull and F.auctionSpamWhenFull ~= false) and 2.3 or 20
    if now < AUC_STATE.cooldownUntil or (now - AUC_STATE.lastListAt < minGap) then return end

    -- 2) Only refresh Auction("mine") if we actually have active listings (and on its own tick, never right before list!)
    if hasActiveListings and (now - AUC_STATE.lastMineAt >= 90) then
        AUC_STATE.lastMineAt = now
        safeInvoke("Auction", "mine")
        AUC_STATE.cooldownUntil = math.max(AUC_STATE.cooldownUntil, now + 4)
        return
    end

    local ah = rawget(data, "ah")
    local maxSlots = (lp and lp:GetAttribute("VIP") == true) and 2 or 1
    if type(ah) == "table" then
        local outTbl = rawget(ah, "out")
        local activeCnt = (type(outTbl) == "table") and countTable(outTbl) or 0
        if activeCnt >= maxSlots then
            AUC_STATE.snipingFull = false
            AUC_STATE.snipeTries = 0
            local sig = "slots:" .. tostring(activeCnt) .. "/" .. tostring(maxSlots)
            if AUC_STATE.lastSkipSig ~= sig then
                AUC_STATE.lastSkipSig = sig
                logBot("Auction slots pribadi penuh (" .. tostring(activeCnt) .. "/" .. tostring(maxSlots) .. ") -> menunggu selesai/laku")
            end
            return
        end
        local cdTs = tonumber(rawget(ah, "cd")) or 0
        if cdTs > os.time() then
            AUC_STATE.snipingFull = false
            AUC_STATE.snipeTries = 0
            local rem = cdTs - os.time()
            local sig = "cd:" .. tostring(math.floor(rem / 60))
            if AUC_STATE.lastSkipSig ~= sig then
                AUC_STATE.lastSkipSig = sig
                logBot("Auction cooldown tersisa " .. tostring(rem) .. "s")
            end
            return
        end
    end

    -- 3) Parse user category, rarity, stack & keyword filters
    local catPref = tostring(O.auctionCategory or "All Matching")
    local allowGear = (catPref == "All Matching" or catPref:find("Gear") ~= nil)
    local allowPet = (catPref == "All Matching" or catPref:find("Pet") ~= nil)
    local allowUnit = (catPref == "All Matching" or catPref:find("Unit") ~= nil or catPref:find("Fighter") ~= nil)
    local allowStack = (catPref == "All Matching" or catPref:find("Item") ~= nil or catPref:find("Stack") ~= nil)

    local gearPref = tostring(O.auctionGearMinRarity or "Mythic Only (Keep Secret/Divine Safe)")
    local gearMinR, gearMaxR = 5, 8
    if catPref:find("Mythic Only") or gearPref:find("Mythic Only") then
        gearMinR, gearMaxR = 5, 5
    elseif gearPref:find("Off") then
        allowGear = false
    elseif gearPref:find("Divine") then
        gearMinR, gearMaxR = 8, 8
    elseif gearPref:find("Secret") then
        gearMinR, gearMaxR = 7, 8
    elseif gearPref:find("Limited") then
        gearMinR, gearMaxR = 6, 8
    else
        gearMinR, gearMaxR = 5, 8
    end

    local petPref = tostring(O.auctionPetMinRarity or "Mythic Only (Keep Secret/Divine Safe)")
    local petMinR, petMaxR = 5, 5
    if petPref:find("Off") then
        allowPet = false
    elseif petPref:find("Keep Secret") then
        petMaxR = 5
        if petPref:find("Epic") then petMinR = 3
        elseif petPref:find("Legendary") then petMinR = 4
        else petMinR = 5 end
    elseif petPref:find("Divine Only") then
        petMinR, petMaxR = 6, 99
    elseif petPref:find("Legendary") then
        petMinR, petMaxR = 4, 5 -- backward-compatible: keep Divine safe by default
    elseif petPref:find("Epic") then
        petMinR, petMaxR = 3, 5
    else
        petMinR, petMaxR = 5, 99
    end

    local allowedStacks = {}
    for tok in string.gmatch(tostring(O.auctionStackKinds or "mtoken, ekey, beast"), "[^,%s]+") do
        allowedStacks[tok:lower()] = true
    end

    local filters = {}
    for tok in string.gmatch(tostring(O.auctionItemFilter or ""), "[^,]+") do
        local clean = tok:lower():gsub("^%s+", ""):gsub("%s+$", "")
        if #clean > 0 then table.insert(filters, clean) end
    end
    local function matchesFilter(idStr, labelStr)
        if #filters == 0 then return true end
        local hay = (tostring(idStr or "") .. " " .. tostring(labelStr or "")):lower()
        for _, kw in ipairs(filters) do
            if hay:find(kw, 1, true) then return true end
        end
        return false
    end

    local cands = {}
    local gearDbg = { tot = 0, worn = 0, up = 0, lk = 0 }

    -- 3a) Unequipped, unlocked Mythic+ Gear
    if allowGear then
        local gearTbl = rawget(data, "gear")
        local equipTbl = rawget(data, "equip") or {}
        local pendingGid = rawget(data, "smithPending")
        local wornSet = {}
        if type(equipTbl) == "table" then
            for _, slots in pairs(equipTbl) do
                if type(slots) == "table" then
                    for _, gid in pairs(slots) do
                        if type(gid) == "string" then wornSet[gid] = true end
                    end
                end
            end
        end
        local skipUpgraded = (F.auctionSkipUpgradedGear ~= false)
        if type(gearTbl) == "table" then
            for gid, gv in pairs(gearTbl) do
                if type(gv) == "table" then
                    local gr = tonumber(gv.r) or 1
                    local glv = tonumber(gv.l) or 0
                    if gr >= math.max(5, gearMinR) and gr <= gearMaxR then
                        gearDbg.tot += 1
                        if wornSet[gid] then
                            gearDbg.worn += 1
                        elseif gv.lk or gid == pendingGid then
                            gearDbg.lk += 1
                        elseif skipUpgraded and glv > 0 then
                            gearDbg.up += 1
                        else
                            local tid = tostring(gv.t or gid)
                            local lbl = prettyName(tid)
                            if matchesFilter(gid .. " " .. tid, lbl) then
                                local pr = AUC_CFG.gearPrice[gr] or AUC_CFG.gearPrice[5]
                                local fee = (gr >= 7) and AUC_CFG.fees.secret or ((gr == 6) and AUC_CFG.fees.limited or AUC_CFG.fees.mythic)
                                table.insert(cands, {
                                    prio = 2000 + gr * 100 + glv,
                                    k = "gear", id = gid, n = 1, label = lbl .. " (r=" .. gr .. ")",
                                    minP = pr[1], maxP = pr[2], baseFee = fee,
                                })
                            end
                        end
                    end
                end
            end
        end
    end

    -- 3b) Unequipped, unlocked Pets
    if allowPet then
        local pBag = rawget(data, "petBag")
        local curPetId = rawget(data, "petId")
        local skipShiny = (F.auctionSkipShinyPets ~= false)
        if type(pBag) == "table" then
            for pid, pv in pairs(pBag) do
                if pid ~= curPetId and type(pv) == "table" and type(pv.k) == "string" and not pv.lk then
                    local prNum = PET_RARITY_NUM[pv.k] or 1
                    local isShiny = (tonumber(pv.sh) or 0) > 0
                    if prNum >= petMinR and prNum <= petMaxR and not (skipShiny and isShiny) then
                        local lbl = prettyName(pv.k)
                        if matchesFilter(pid .. " " .. pv.k, lbl) then
                            local pr = AUC_CFG.petPrice[prNum] or AUC_CFG.petPrice[4]
                            local fee = (prNum >= 6) and AUC_CFG.fees.unit or ((prNum == 5) and AUC_CFG.fees.mythic or AUC_CFG.fees.low)
                            table.insert(cands, {
                                prio = 1500 + prNum * 100 + (tonumber(pv.st) or 0) * 10,
                                k = "pet", id = pid, n = 1, label = lbl .. " Pet",
                                minP = pr[1], maxP = pr[2], baseFee = fee,
                            })
                        end
                    end
                end
            end
        end
    end

    -- 3c) Unopened Secret/Divine/Limited Units (sc_<hid> etc.) & Stackable Items
    if allowUnit then
        local unopenedMap = collectUnopenedUnits(data)
        for hid, info in pairs(unopenedMap) do
            local have = math.floor(tonumber(info.count) or 0)
            local stackId = tostring(info.stackKey or ("sc_" .. hid))
            if have >= 1 then
                local lbl = prettyName(hid) .. " (Unopened)"
                if matchesFilter(stackId .. " " .. hid, lbl) then
                    table.insert(cands, {
                        prio = 3000,
                        k = "stack", id = stackId, n = 1,
                        label = lbl,
                        minP = AUC_CFG.unitPrice[1], maxP = AUC_CFG.unitPrice[2],
                        baseFee = AUC_CFG.fees.unit,
                    })
                end
            end
        end
    end
    if allowUnit or allowStack then
        local eggsTbl = rawget(data, "eggs")
        local reqQty = math.floor(tonumber(T.auctionStackQty) or 1)
        if type(eggsTbl) == "table" then
            for skey, rawCnt in pairs(eggsTbl) do
                local have = math.floor(tonumber(rawCnt) or 0)
                local keyStr = tostring(skey)
                local lowKey = keyStr:lower()
                if have >= 1 then
                    local isChar = lowKey:sub(1, 5) == "char:"
                    local isFskin = lowKey:sub(1, 6) == "fskin:"
                    local useThis = false
                    local unitMin, unitMax, baseFee, prio = 100, 100000, AUC_CFG.fees.low, 500
                    if isChar and allowUnit then
                        useThis = true
                        unitMin, unitMax = AUC_CFG.unitPrice[1], AUC_CFG.unitPrice[2]
                        baseFee = AUC_CFG.fees.unit
                        prio = 3000
                    elseif (not isChar) and allowStack and (allowedStacks[lowKey] or (#filters > 0)) then
                        useThis = true
                        if isFskin then
                            unitMin, unitMax = AUC_CFG.fskinPrice[1], AUC_CFG.fskinPrice[2]
                            baseFee = AUC_CFG.fees.mythic
                            prio = 1200
                        else
                            local sp = AUC_CFG.stackPrice[lowKey] or AUC_CFG.otherPrice
                            unitMin, unitMax = sp[1], sp[2]
                            baseFee = (lowKey == "mtoken") and AUC_CFG.fees.mythic or AUC_CFG.fees.low
                            prio = 800 + math.min(have, 100)
                        end
                    end
                    if useThis then
                        local lbl = isChar and prettyName(keyStr:sub(6)) or prettyName(keyStr)
                        if matchesFilter(keyStr, lbl) then
                            local q = (reqQty <= 0) and math.min(have, 100) or math.clamp(reqQty, 1, math.min(have, 100))
                            if isChar then q = 1 end
                            table.insert(cands, {
                                prio = prio,
                                k = "stack", id = keyStr, n = q,
                                label = lbl .. (q > 1 and (" x" .. tostring(q)) or ""),
                                minP = unitMin * q, maxP = math.min(AUC_CFG.maxPrice, unitMax * q),
                                baseFee = baseFee,
                            })
                        end
                    end
                end
            end
        end
    end

    if #cands == 0 then
        AUC_STATE.snipingFull = false
        if AUC_STATE.lastSkipSig ~= "empty" then
            AUC_STATE.lastSkipSig = "empty"
            local info = allowGear and (" (Gear sesuai rarity: total=" .. gearDbg.tot .. ", dipakai=" .. gearDbg.worn .. ", +1+=" .. gearDbg.up .. ", locked=" .. gearDbg.lk .. ")") or ""
            logBot("Auction Auto-List: belum ada item yang cocok dengan filter kategori/rarity" .. info)
        end
        return
    end

    table.sort(cands, function(a, b) return a.prio > b.prio end)
    local pick = cands[1]

    -- 4) Compute legal Starting Price, optional Buy Now, Duration & Listing Fee
    local mode = tostring(O.auctionPriceMode or "Custom Fixed Price")
    local customStart = math.floor(tonumber(T.auctionStartPrice) or 0)
    local startPrice = pick.minP
    if mode == "Custom Fixed Price" then
        startPrice = (customStart > 0) and customStart or pick.minP
    elseif mode == "Min Price x2" then
        startPrice = pick.minP * 2
    elseif mode == "Min Price x5" then
        startPrice = pick.minP * 5
    elseif mode:find("Mid") then
        startPrice = math.floor(pick.minP + (pick.maxP - pick.minP) * 0.25)
    end
    startPrice = math.clamp(math.floor(startPrice), pick.minP, pick.maxP)

    local rawBuyout = math.floor(tonumber(T.auctionBuyoutPrice) or 0)
    local buyout = nil
    if rawBuyout > 0 then
        buyout = math.clamp(math.max(rawBuyout, startPrice + 1), startPrice + 1, AUC_CFG.maxPrice)
    end

    local durStr = tostring(O.auctionDuration or "1h")
    local hours = AUC_CFG.hoursMap[durStr] or 1

    local fee = math.max(pick.baseFee, math.floor(startPrice * 0.02), 10)
    local gemBuf = math.max(0, math.floor(tonumber(T.auctionMinGemsForFee) or 0))
    local curGems = tonumber(rawget(data, "gems")) or 0
    if curGems < fee + gemBuf then
        local sig = "gems:" .. tostring(fee + gemBuf)
        if AUC_STATE.lastSkipSig ~= sig then
            AUC_STATE.lastSkipSig = sig
            logBot("Auction Auto-List butuh " .. tostring(fee + gemBuf) .. " Gems (Fee " .. tostring(fee) .. " + Buffer " .. tostring(gemBuf) .. ", punya " .. tostring(curGems) .. ")")
        end
        return
    end

    AUC_STATE.lastListAt = now
    -- Verified official APL Auction("list") 2-arg signature: (refTable, optsTable)
    -- Never send 1-arg first or it wastes ListGap (2s) and causes "Wait a moment"!
    local refTbl = { k = pick.k, id = pick.id }
    if pick.k == "stack" then refTbl.n = pick.n end
    local optTbl = { p = startPrice, h = hours }
    if buyout then optTbl.b = buyout end
    local ok, res = safeInvoke("Auction", "list", refTbl, optTbl)

    if ok and type(res) == "table" and res.ok == true then
        local tries = AUC_STATE.snipeTries + 1
        AUC_STATE.lastSkipSig = ""
        AUC_STATE.snipingFull = false
        AUC_STATE.snipeTries = 0
        AUC_STATE.waitStreak = 0
        AUC_STATE.cooldownUntil = now + 30
        local boInfo = buyout and (" | BuyNow=" .. tostring(buyout)) or ""
        local snipeInfo = (tries > 1) and (" (snipe #" .. tostring(tries) .. "!)") or ""
        logBot("Auction LISTED: " .. pick.label .. " | Start=" .. tostring(startPrice) .. boInfo .. " | " .. durStr .. " | Fee=-" .. tostring(res.fee or fee) .. snipeInfo)
        currentActivity = "Auction Listed: " .. pick.label
        task.wait(0.5)
    else
        local msg = (type(res) == "table" and res.msg) and tostring(res.msg) or serializeShort(res)
        local low = msg:lower()
        local isPersonalBlock = low:find("no free") or low:find("your auction") or low:find("cooldown") or low:find("next auction") or low:find("fee") or low:find("gem") or low:find("level") or low:find("region") or low:find("closed") or low:find("lock") or low:find("equip") or low:find("take it off")
        local isMailFull = low:find("mail") ~= nil
        local isWaitThrottle = (not isPersonalBlock and not isMailFull) and (low:find("wait") or low:find("moment") or low:find("fast") or low:find("second"))
        local isGlobalFull = (not isPersonalBlock and not isMailFull and not isWaitThrottle) and (low:find("full") or low:find("cap") or low:find("2000") or low:find("shard") or low:find("busy") or low:find("space") or low:find("try again") or low:find("slot") or low:find("limit"))
        if isMailFull and wantMail then
            safeInvoke("Auction", "claim", "all")
            AUC_STATE.lastClaimAt = now
            AUC_STATE.cooldownUntil = now + 5
            logBot("Auction Mail penuh -> auto claim all & retry list!")
        elseif isWaitThrottle and F.auctionSpamWhenFull ~= false then
            AUC_STATE.snipingFull = true
            AUC_STATE.snipeTries += 1
            AUC_STATE.waitStreak += 1
            local retrySec = (type(res) == "table" and tonumber(res.retryAfter)) or nil
            local waitSec = retrySec and math.clamp(retrySec + 0.5, 3, 20)
                or (AUC_STATE.waitStreak == 1 and 4.0 or (AUC_STATE.waitStreak == 2 and 7.5 or 11.0))
            AUC_STATE.cooldownUntil = now + waitSec
            if AUC_STATE.snipeTries <= 2 or AUC_STATE.snipeTries % 15 == 0 then
                logBot("Auction rate-wait (" .. msg .. ") -> retry #" .. tostring(AUC_STATE.snipeTries) .. " in " .. tostring(waitSec) .. "s untuk " .. pick.label)
            end
        elseif isGlobalFull and F.auctionSpamWhenFull ~= false then
            AUC_STATE.snipingFull = true
            AUC_STATE.snipeTries += 1
            AUC_STATE.waitStreak = 0
            -- Respect official ListGap = 2s (use 2.6s to avoid rate-limit while sniping the very next free slot!)
            AUC_STATE.cooldownUntil = now + 2.6
            if AUC_STATE.snipeTries == 1 then
                logBot("Auction Global FULL (" .. msg .. ") -> auto-spam snipe slot tiap 2.6s untuk " .. pick.label .. "!")
            elseif AUC_STATE.snipeTries % 25 == 0 then
                logBot("Auction spam snipe #" .. tostring(AUC_STATE.snipeTries) .. " (" .. pick.label .. ") masih full, lanjut spam...")
            end
        else
            local isStaleItem = low:find("don't have") or low:find("dont have") or low:find("not found")
            if isStaleItem then
                if pick.k == "gear" and type(data.gear) == "table" then data.gear[pick.id] = nil end
                if pick.k == "pet" and type(data.petBag) == "table" then data.petBag[pick.id] = nil end
                AUC_STATE.lastSkipSig = ""
                AUC_STATE.lastListAt = 0
                AUC_STATE.cooldownUntil = now + 0.6
                logBot("Auction: hapus ghost ID " .. tostring(pick.id) .. " (" .. pick.label .. ") dari cache -> lanjut item berikutnya!")
            else
                AUC_STATE.snipingFull = false
                AUC_STATE.snipeTries = 0
                AUC_STATE.waitStreak = 0
                AUC_STATE.cooldownUntil = now + 60
                if AUC_STATE.lastSkipSig ~= ("err:" .. msg) then
                    AUC_STATE.lastSkipSig = "err:" .. msg
                    logBot("Auction list (" .. pick.label .. ") ditolak -> " .. msg .. " | res=" .. serializeShort(res))
                end
            end
        end
    end
end

local codeState = _HOT.persist.codeState
if type(codeState) ~= "table" then
    codeState = {}
    _HOT.persist.codeState = codeState
end
local lastCodeCheckLv = -1

local function getPlayerLevel(data)
    return math.floor(tonumber((data and rawget(data, "level")) or (lp and lp:GetAttribute("Level")) or 1) or 1)
end

local function doAutoRedeemCodes(data)
    if not data then return end
    local curLv = getPlayerLevel(data)
    if curLv == lastCodeCheckLv then return end
    lastCodeCheckLv = curLv

    local alreadyMap = {}
    local redeemedTbl = rawget(data, "codes")
    if type(redeemedTbl) == "table" then
        for k, v in pairs(redeemedTbl) do
            if type(k) == "string" and v then alreadyMap[k:upper()] = true end
            if type(v) == "string" then alreadyMap[v:upper()] = true end
        end
    end

    local list = {}
    local seen = {}
    if F.autoRedeemBuiltinCodes ~= false then
        for _, entry in ipairs(BUILTIN_CODES) do
            local c = entry.code:upper()
            if not seen[c] then
                seen[c] = true
                table.insert(list, { code = c, minLv = entry.minLv or 0 })
            end
        end
    end
    local rawCodes = tostring(O.redeemCodes or "")
    for token in string.gmatch(rawCodes, "[^,%s]+") do
        local cPart, lvPart = string.match(token, "^([^:]+):?(%d*)$")
        if cPart and #cPart > 0 then
            local c = cPart:upper()
            if not seen[c] then
                seen[c] = true
                table.insert(list, { code = c, minLv = tonumber(lvPart) or 0 })
            end
        end
    end

    for _, entry in ipairs(list) do
        local c = entry.code
        if not alreadyMap[c] and codeState[c] ~= "done" and curLv >= entry.minLv then
            local ok, res = safeInvoke("Code", c)
            local msg = (type(res) == "table" and res.msg) and tostring(res.msg) or serializeShort(res)
            local lowMsg = msg:lower()
            if ok and type(res) == "table" and res.ok == true then
                codeState[c] = "done"
                logBot("Code(" .. c .. ") REDEEMED at Lv." .. curLv .. "!")
            elseif lowMsg:find("already") or lowMsg:find("expired") or lowMsg:find("invalid") or lowMsg:find("used") then
                codeState[c] = "done"
            elseif lowMsg:find("level") or lowMsg:find("lv") then
                codeState[c] = "wait_lv"
            else
                codeState[c] = "retry"
            end
            task.wait(0.4)
        end
    end
end

local claimedLocalCache = {}
local lastMailClaimAt = 0

local function doClaimsAndDaily(data)
    if F.autoDaily then
        local daily = rawget(data, "daily")
        if type(daily) == "table" and daily.claimed == false then
            local ok, res = safeInvoke("Claim", "daily")
            if ok and type(res) == "table" and res.ok == true then logBot("Claim(daily) OK") end
        end
    end

    if F.autoClaim or F.autoMissions then
        -- 1) Pure-Remote bulk Mission + Achievement + Milestone + Bonus claims (zero require() RAM!)
        local ok, res = safeInvoke("Claim", "all")
        if ok and type(res) == "table" and res.ok == true then logBot("Claim(all) OK") end
        local q = rawget(data, "quest")
        if type(q) == "table" and q.bonus == false then
            local bok, bres = safeInvoke("Claim", "bonus")
            if bok and type(bres) == "table" and bres.ok == true then logBot("Claim(bonus) OK") end
        end

        -- 2) Claim Index Collection Milestones (own8..own80 -> +33,000+ free Gems & Eggs!)
        local claimedMs = rawget(data, "milestones")
        local ownedCnt = countTable(rawget(data, "owned"))
        for _, mid in ipairs(INDEX_MILESTONES) do
            local reqN = tonumber(mid:match("%d+")) or 999
            local already = claimedLocalCache["ms:" .. mid] or (type(claimedMs) == "table" and claimedMs[mid] == true)
            if ownedCnt >= reqN and not already then
                local mok, mres = safeInvoke("Claim", "milestone", mid)
                if mok and type(mres) == "table" and mres.ok == true then
                    claimedLocalCache["ms:" .. mid] = true
                    logBot("Claim Index Milestone(" .. mid .. ") OK!")
                end
                task.wait(0.2)
            end
        end

        -- 3) Claim Mailbox rewards every 3 minutes (WB rank, Guild rewards, event gifts)
        if os.clock() - lastMailClaimAt >= 180 then
            lastMailClaimAt = os.clock()
            local mlok, mlres = safeInvoke("Mail", "claimall")
            if mlok and type(mlres) == "table" and mlres.ok == true then
                logBot("Mail(claimall) OK!")
            end
        end
    end

    if F.autoOfflineClaim ~= false then
        local off = rawget(data, "offline")
        if type(off) == "table" and (tonumber(off.secs) or 0) >= 60 then
            local ook, ores = safeInvoke("Claim", "offline")
            if ook and type(ores) == "table" and ores.ok == true then logBot("Claim(offline) OK") end
        end
    end
end

local function doRamen(data)
    if not F.autoRamen then return end
    local pref = tostring(O.ramenPreferredMeal or "Auto Best")
    local order = {}
    if pref ~= "Auto Best" then
        for _, rec in ipairs(RAMEN_RECIPES) do
            if rec.label:lower() == pref:lower() or rec.id == pref:lower() then
                table.insert(order, rec)
                break
            end
        end
    end
    if #order == 0 then order = RAMEN_RECIPES end

    local ingr = rawget(data, "ingr")
    if type(ingr) == "table" then
        for _, rec in ipairs(order) do
            local canCook = true
            for ik, reqAmt in pairs(rec.need) do
                if (tonumber(ingr[ik]) or 0) < reqAmt then canCook = false; break end
            end
            if canCook then
                local ok, res = safeInvoke("Ramen", "cook", rec.id)
                if ok and type(res) == "table" and res.ok == true then
                    logBot("Ramen cook(" .. rec.label .. ") OK")
                    task.wait(0.35)
                    safeInvoke("Ramen", "eat", rec.id)
                end
                break
            end
        end
    end

    local foods = rawget(data, "foods")
    if type(foods) == "table" then
        for _, rec in ipairs(order) do
            if (tonumber(foods[rec.id]) or 0) > 0 then
                safeInvoke("Ramen", "eat", rec.id)
                break
            end
        end
    end
end

local function doTavern(data)
    if not F.autoTavern then return end
    local tav = rawget(data, "tav")
    if type(tav) ~= "table" then return end
    local runs = tav.run
    if type(runs) == "table" then
        for slotKey, r in pairs(runs) do
            if type(r) == "table" then
                local endAt = tonumber(r.at) or tonumber(r.endAt) or 0
                if endAt > 0 and os.time() >= endAt then
                    local ok, res = safeInvoke("Tavern", "collect", slotKey)
                    if ok and type(res) == "table" and res.ok == true then
                        logBot("Tavern collect(" .. tostring(slotKey) .. ") OK")
                        task.wait(0.35)
                    end
                end
            end
        end
    end
    local activeSlots = countTable(runs)
    if activeSlots < 3 then
        local teamSet = {}
        for _, hid in ipairs(getTeamArray(data)) do teamSet[hid] = true end
        local bench = {}
        local owned = rawget(data, "owned")
        if type(owned) == "table" then
            for hid in pairs(owned) do
                if not teamSet[hid] then table.insert(bench, hid) end
            end
        end
        if #bench >= 2 then
            local prefH = tostring(O.tavernQuestHours or "Every quest")
            local targetIdx = (prefH == "1") and 1 or (prefH == "4") and 2 or (prefH == "8") and 3 or nil
            local sent = false
            for idx = 1, 4 do
                if not targetIdx or idx == targetIdx then
                    local ok, res = safeInvoke("Tavern", "send", idx, { bench[1], bench[2] })
                    if ok and type(res) == "table" and res.ok == true then
                        logBot("Tavern send(slot " .. idx .. ") OK")
                        sent = true
                        break
                    end
                end
            end
            if not sent and F.tavernFreeReroll and (tonumber(tav.re) or 0) == 0 then
                safeInvoke("Tavern", "reroll")
            end
        end
    end
end

local function doBondFocus(data)
    if not F.autoBondFocus then return end
    local team = getTeamArray(data)
    if #team == 0 then return end
    local curFocus = tostring(rawget(data, "bondOn") or "")
    local bondTbl = rawget(data, "bond") or {}
    local onTeam = false
    for _, hid in ipairs(team) do
        if hid == curFocus then onTeam = true; break end
    end
    if not onTeam then
        local bestHero, lowXp = team[1], math.huge
        for _, hid in ipairs(team) do
            local xp = tonumber(bondTbl[hid]) or 0
            if xp < lowXp then lowXp = xp; bestHero = hid end
        end
        if bestHero and bestHero ~= curFocus then
            local ok, res = safeInvoke("Bond", "focus", bestHero)
            if ok and type(res) == "table" and res.ok == true then logBot("Bond focus -> " .. bestHero) end
        end
    end
end

local function doGuildMaintenance(data)
    if not F.autoGuild then return end
    local gid = tostring(rawget(data, "guild") or "")
    if #gid == 0 then
        local targetName = tostring(O.joinGuild or ""):gsub("^%s+", ""):gsub("%s+$", "")
        if #targetName > 0 then
            local ok, res = safeInvoke("Guild", "browse", targetName)
            if ok and type(res) == "table" and type(res.list) == "table" and res.list[1] then
                local g = res.list[1]
                local gTarget = g.id or g.guildId
                if gTarget then
                    local jok, jres = safeInvoke("Guild", "join", gTarget)
                    if jok and type(jres) == "table" and jres.ok == true then
                        logBot("Joined guild: " .. tostring(g.name or gTarget))
                    end
                end
            end
        end
        return
    end
    safeInvoke("Guild", "checkin")
    safeInvoke("Guild", "claim")
    safeInvoke("Guild", "bossclaim")
    safeInvoke("Guild", "openbag")
    if F.autoGuildDonate then safeInvoke("Guild", "donate") end
end

-- ============================================================================
-- BATTLE LAUNCHERS (Raid w/ Difficulty & Party, Story w/ Diff & Stage, Events)
-- ============================================================================
local raidCursor = 1
local elemCursor = 1

local function tryStartRaid(data)
    if not F.autoRaid then return false end
    local bosses = getRaidPriorityIds()
    local bid = bosses[raidCursor] or bosses[1]
    raidCursor = (raidCursor % #bosses) + 1
    local diff = resolveRaidDiff(data)
    local diffName = RAID_DIFF_LABELS[diff] or "Normal"
    local partyMode = tostring(O.raidPartyMode or "Solo")

    -- Option 1: Try joining an existing open party in this server
    if partyMode ~= "Solo" then
        local lok, lres = safeInvoke("Raid", "list")
        if lok and type(lres) == "table" and type(lres.parties) == "table" then
            local bossSet = {}
            for _, b in ipairs(bosses) do bossSet[b] = true end
            for _, party in ipairs(lres.parties) do
                if type(party) == "table" and party.id and bossSet[party.boss] and (not party.diff or party.diff == diff) then
                    local jok, jres = safeInvoke("Raid", "join", party.id)
                    if jok and type(jres) == "table" and jres.ok == true then
                        currentActivity = "Raid Party: " .. prettyName(party.boss) .. " (" .. diffName .. ")"
                        logBot("Joined Raid Party " .. tostring(party.boss) .. " [" .. diffName .. "]")
                        return true
                    end
                end
            end
        end
        if partyMode == "Join Open Party Only" then return false end
    end

    -- Option 2: Create solo lobby with exact boss + difficulty and start immediately (< 1s fast re-queue!)
    local cok, cres = safeInvoke("Raid", "create", bid, diff)
    if not (cok and type(cres) == "table" and cres.ok == true) then
        -- Still sitting on post-raid result/lobby screen? Leave immediately & retry create
        safeInvoke("Raid", "leave")
        task.wait(0.12)
        cok, cres = safeInvoke("Raid", "create", bid, diff)
    end
    if cok and type(cres) == "table" and cres.ok == true then
        task.wait(0.12)
        local sok, sres = safeInvoke("Raid", "start")
        -- If kill was faster than server's StartGap (8s), retry start cleanly inside the open lobby
        local startRetries = 0
        while not (sok and type(sres) == "table" and sres.ok == true) and startRetries < 5 do
            local smsg = (type(sres) == "table" and sres.msg) and tostring(sres.msg):lower() or ""
            if smsg:find("wait") or smsg:find("soon") or smsg:find("gap") or smsg:find("fast") or smsg:find("second") or smsg:find("cooldown") then
                startRetries += 1
                task.wait(0.85)
                sok, sres = safeInvoke("Raid", "start")
            else
                break
            end
        end
        if sok and type(sres) == "table" and sres.ok == true then
            BATTLE_STATE.kind = "raid"
            BATTLE_STATE.raidFastRequeue = (F.raidAutoRepeat ~= false)
            BATTLE_STATE.raidEnteredFight = false
            BATTLE_STATE.raidsBefore = tonumber(rawget(data, "raidWins")) or tonumber(rawget(data, "raids")) or 0
            BATTLE_STATE.raidStartedAt = os.clock()
            currentActivity = "Raid: " .. prettyName(bid) .. " (" .. diffName .. ")"
            logBot("Started Raid(" .. bid .. ", " .. diffName .. ") [Fast]")
            return true
        end
    end
    return false
end

local function getStoryTableForDiff(data, diff)
    local d = tostring(diff or "normal"):lower()
    if d == "hard" then return rawget(data, "storyHard") end
    if d == "night" or d == "nightmare" then return rawget(data, "storyNight") end
    if d == "abyss" then return rawget(data, "storyAbyss") end
    return rawget(data, "story")
end

local function tryStartStory(data, overrideStage, overrideDiff, isFallbackRun)
    if not F.autoStory then return false end
    local stageIdx, diff = resolveStoryTarget(data)
    if overrideStage then stageIdx = math.max(1, math.min(65, math.floor(overrideStage))) end
    if overrideDiff then diff = overrideDiff end
    local clearedBefore = getHighestCleared(getStoryTableForDiff(data, diff))
    currentActivity = (isFallbackRun and "Story Fallback · " or "Story ") .. diff:gsub("^%l", string.upper) .. " " .. stageLabel(stageIdx)
    local ok, res = safeInvoke("Story", "start", stageIdx, diff)
    logBot((isFallbackRun and "StoryFallback(" or "Story(") .. stageIdx .. "," .. diff .. ") -> " .. serializeShort(res))
    if ok and type(res) == "table" and res.ok ~= false then
        BATTLE_STATE.kind = "story"
        BATTLE_STATE.storyStage = stageIdx
        BATTLE_STATE.storyDiff = diff
        BATTLE_STATE.storyClearedBefore = clearedBefore
        BATTLE_STATE.storyIsFallback = isFallbackRun == true
        return true
    end
    return false
end

local function tryStartWorldBoss()
    if not F.autoWorldBoss then return false end
    local ok, wbv = safeInvoke("WorldBoss", "view")
    if ok and type(wbv) == "table" and wbv.alive == true and not wbv.dead then
        local fok, fres = safeInvoke("WorldBoss", "fight")
        if fok and type(fres) == "table" and fres.ok == true then
            currentActivity = "Fighting World Boss"
            logBot("Entered World Boss!")
            return true
        end
    end
    return false
end

local function tryStartGuildBoss(data)
    if not (F.autoGuild and F.autoGuildBoss ~= false) then return false end
    if #(tostring(rawget(data, "guild") or "")) == 0 then return false end
    local fok, fres = safeInvoke("Guild", "bossstart")
    if fok and type(fres) == "table" and fres.ok == true then
        currentActivity = "Fighting Guild Boss"
        logBot("Started Guild Boss!")
        return true
    end
    return false
end

local function tryStartBossRush(data)
    if not F.autoBossRush then return false end
    local clearAt = tonumber(rawget(data, "rushClearAt")) or 0
    if os.time() < clearAt + 3600 then return false end
    local ok, res = safeInvoke("Rush", "start", "bijuu")
    if ok and type(res) == "table" and res.ok == true then
        currentActivity = "Boss Rush (Bijuu)"
        logBot("Started Boss Rush!")
        return true
    end
    return false
end

local function tryStartElemRush(data)
    if not F.autoElementalRush then return false end
    local keys = tonumber(rawget(data, "elemKeys")) or 0
    local keep = tonumber(T.elemKeysToKeep) or 0
    if keys - keep <= 0 then return false end
    local list = getElemPriorityIds()
    local eBoss = list[elemCursor] or list[1]
    elemCursor = (elemCursor % #list) + 1
    local ok, res = safeInvoke("Elem", "start", eBoss)
    if ok and type(res) == "table" and res.ok == true then
        currentActivity = "Elem Rush: " .. prettyName(eBoss)
        logBot("Started Elem Rush(" .. eBoss .. ")")
        return true
    end
    return false
end

local function tryStartArena()
    if not F.autoArena then return false end
    local ok, aRes = safeInvoke("Arena", "list")
    if not (ok and type(aRes) == "table" and type(aRes.list) == "table" and #aRes.list > 0) then return false end
    local pref = tostring(O.arenaTarget or "Lowest Power")
    local tgt = aRes.list[1]
    if pref == "Lowest Power" then
        for _, op in ipairs(aRes.list) do
            if (tonumber(op.power) or 9e15) < (tonumber(tgt.power) or 9e15) then tgt = op end
        end
    elseif pref == "Highest Rating" then
        for _, op in ipairs(aRes.list) do
            if (tonumber(op.rating) or 0) > (tonumber(tgt.rating) or 0) then tgt = op end
        end
    end
    if tgt and tgt.userId then
        local fok, fres = safeInvoke("Arena", "fight", tgt.userId)
        if fok and type(fres) == "table" and fres.ok == true then
            currentActivity = "Arena Match"
            logBot("Started Arena vs " .. tostring(tgt.userId))
            return true
        end
    end
    return false
end

-- ============================================================================
-- STARTUP HANDSHAKE & SERVER SETTINGS SYNC (Hot-Reload Safe)
-- ============================================================================
if not directData._synced then
    report("Booting APL v2.7...", tostring(O.mode or "Auto Balanced"), "Syncing Data")
    task.wait(4)
end
local data = getData()
snapshotInitialSecrets(data)
pushStats(data)

local primaryMode = tostring(O.mode or "Auto Balanced")
local isEndgame = false
local isKaitun = false
local isKaitunV2 = false
local isInfMode = false

local LOOP = {
    lastClaimAt = 0,
    lastMaintAt = 0,
    lastSideAt = 0,
    lastBattleStartAt = 0,
    lastGuildBossAt = 0,
    lastArenaAt = 0,
    lastRaidAt = 0,
    spentGems = 0,
    lastObservedWave = 0,
    lastWaveAdvanceAt = os.clock(),
    storyFailCount = 0,
}

local function applyLiveSettings(dataObj, isHotApply)
    SETTINGS = _G.NAATH_SETTINGS or NAATH_SETTINGS or { features = {}, options = {}, tuning = {} }
    F = SETTINGS.features or {}
    O = SETTINGS.options or {}
    T = SETTINGS.tuning or {}
    DELAY = math.max(0.8, tonumber(T.actionDelaySec) or 1.5)
    if type(_HOT.enforcer) == "function" then
        _HOT.enforcer()
    end
    primaryMode = tostring(O.mode or "Auto Balanced")
    isEndgame = primaryMode:find("Endgame") ~= nil
    isKaitun = primaryMode:find("Kaitun") ~= nil or isEndgame
    isKaitunV2 = primaryMode:find("v2") ~= nil or primaryMode:find("Fast Power") ~= nil or isEndgame
    isInfMode = (primaryMode == "Infinite Wave" or primaryMode == "Fast Level (Infinity)" or primaryMode == "Secret Hunt")

    -- Push built-in server flags immediately
    if F.auto2xSpeed then safeFire("Setting", "speed", 2) end
    if F.keepAutoUltsOn then safeFire("Setting", "auto", true) end
    if F.autoStory and primaryMode ~= "Raid Focus" and not isInfMode and not isKaitun then
        safeFire("Setting", "storyAuto", true)
    elseif primaryMode == "Raid Focus" or isInfMode then
        safeFire("Setting", "storyAuto", false)
    end
    -- Turn off server's 5s raidAuto timer so our Fast Leave -> Re-Create loop re-enters under 1s!
    safeFire("Setting", "raidAuto", false)
    BATTLE_STATE.raidFastRequeue = (F.autoRaid and F.raidAutoRepeat ~= false and not isInfMode) and true or false
    if F.autoBossRush and not isInfMode then safeFire("Setting", "opt", "rushAuto", true) end

    -- Smart Wave Reset calculation (auto-tunes to ~65% of Best Wave in Fast Level / Fast Gems / Kaitun if waveResetAt == 0)
    local waveResetVal = math.max(0, math.floor(tonumber(T.waveResetAt) or 0))
    if waveResetVal == 0 and (primaryMode == "Fast Level (Infinity)" or primaryMode == "Fast Gems" or isKaitun) then
        local bw = dataObj and tonumber(rawget(dataObj, "best")) or 0
        if bw >= 50 then
            waveResetVal = math.clamp(math.floor(bw * 0.65), 40, 100)
        else
            waveResetVal = 65
        end
        if not isHotApply then
            logBot("Smart Wave Reset auto-tuned -> W" .. tostring(waveResetVal) .. " (bestW=" .. tostring(bw) .. ")")
        end
    end
    safeFire("Setting", "opt", "waveReset", waveResetVal)
    if F.fightSecretBoss or primaryMode == "Secret Hunt" then
        safeFire("Setting", "opt", "sbAuto", true)
        safeFire("Setting", "opt", "sbIgnore", false)
    else
        safeFire("Setting", "opt", "sbAuto", false)
        safeFire("Setting", "opt", "sbIgnore", true)
    end

    if isHotApply then
        AUC_STATE.lastSkipSig = ""
        AUC_STATE.cooldownUntil = 0
        LOOP.lastMaintAt = 0
        logBot("Live Settings applied | mode=" .. primaryMode .. " | summon=" .. tostring(F.autoSummon == true) .. " | auc=" .. tostring(F.autoAuctionList == true) .. " (" .. tostring(O.auctionCategory or "-") .. ")")
        if dataObj then pcall(syncBestTeam, dataObj) end
    end
end

_G.__NAATH_TEARDOWN = function()
    if _G.__NAATH_GEN == _HOT.gen then
        _G.__NAATH_GEN = _HOT.gen + 1
    end
    for _, conn in ipairs(_HOT.conns) do
        pcall(function() conn:Disconnect() end)
    end
    _HOT.conns = {}
end

_G.__NAATH_APPLY_SETTINGS = function()
    if _G.__NAATH_GEN ~= _HOT.gen then return end
    applyLiveSettings(data or getData(), true)
end

applyLiveSettings(data, false)
logBot("v2.7 active (gen=" .. tostring(_HOT.gen) .. ") | mode=" .. primaryMode .. " | gearCap=" .. tostring(O.gearMaxEquipRarity or "Any") .. " | lv=" .. tostring(getPlayerLevel(data)) .. " | gems=" .. tostring(data and rawget(data, "gems")))

-- Heartbeat TrackStats every 10s
task.spawn(function()
    while _G.__NAATH_GEN == _HOT.gen do
        if not data then data = getData() end
        pushStats(data)
        task.wait(10)
    end
end)

if data then
    syncBestTeam(data)
    doAutoRedeemCodes(data)
end

-- ============================================================================
-- MAIN LOOP HELPERS (Extracted into functions to keep main-chunk registers low!)
-- ============================================================================

local function setSummonActivity(txt)
    if not BATTLE_STATE.inSpecial then
        currentActivity = txt
    end
end

local function normalizeSummonTier(raw)
    local t = tostring(raw or "normal"):lower()
    if t == "gold" or t == "diamond" then return t end
    return "normal"
end

local function getSummonCost(pullSize, bannerArg, tierArg)
    local b = tostring(bannerArg or "standard"):lower()
    local t = normalizeSummonTier(tierArg)
    local base = (b == "queenshounds") and 1000 or 100
    local mult = (t == "diamond") and 75 or ((t == "gold") and 15 or 1)
    return base * mult * (tonumber(pullSize) or 10)
end

local function getSummonWait(pullSize)
    return ((tonumber(pullSize) or 10) >= 50) and 2.12 or 1.12
end

local function getRequestedPullSize()
    local pref = tostring(O.summonSize or "x50"):lower()
    if pref == "x1" then return 1 end
    if pref == "x10" then return 10 end
    return 50
end

local function ensureWornGearUp5(data)
    if not F.autoUpgradeGear then return end
    local gTbl = rawget(data, "gear")
    local eTbl = rawget(data, "equip")
    if type(gTbl) ~= "table" or type(eTbl) ~= "table" then return end
    for _, hid in ipairs(getTeamArray(data)) do
        local slots = eTbl[hid]
        if type(slots) == "table" then
            for _, gid in pairs(slots) do
                local gv = gTbl[gid]
                if type(gv) == "table" and (tonumber(gv.r) or 1) >= 3 and (tonumber(gv.l) or 0) < 5 then
                    doGearAndBlacksmith(data)
                    return
                end
            end
        end
    end
end

local function invokeRollFast(pullSize, bannerArg, tierArg)
    local ok, res
    local b = (bannerArg and bannerArg ~= "standard" and #bannerArg > 0) and bannerArg or nil
    local tier = normalizeSummonTier(tierArg)
    for attempt = 1, 4 do
        if tier ~= "normal" then
            ok, res = safeInvoke("Roll", pullSize, b, tier)
        elseif b then
            ok, res = safeInvoke("Roll", pullSize, b, "normal")
        else
            ok, res = safeInvoke("Roll", pullSize)
        end
        if ok and type(res) == "table" and res.ok ~= false then
            return true, res
        end
        local msg = (type(res) == "table" and res.msg) and tostring(res.msg):lower() or ""
        if attempt < 4 and (msg:find("fast") or msg:find("wait") or msg:find("second")) then
            task.wait(0.45)
        else
            return false, res
        end
    end
    return false, res
end

local function doSummonStep(data)
    if F.autoFreeSummon ~= false then
        local daily = rawget(data, "daily")
        if type(daily) == "table" and tonumber(daily.freeAt) and os.time() >= tonumber(daily.freeAt) then
            local ok, res = safeInvoke("Roll", "free")
            if ok and type(res) == "table" and res.ok == true then
                markNewSummonedSecrets(data, res)
                logBot("Free x10 Summon claimed!")
                task.wait(1)
                syncBestTeam(data)
            end
        end
    end
    if not F.autoSummon then return end

    local gems = tonumber(rawget(data, "gems")) or 0
    local keep = tonumber(T.gemsToKeep) or 0
    local targetPwr = tonumber(T.summonUntilPower) or 0
    local budget = tonumber(T.summonBudget) or 0
    local curPwr = getCurrentPower(data)
    local banner = tostring(O.summonBanner or "standard"):lower()
    local tier = normalizeSummonTier(O.summonTier)
    local tierTag = (tier ~= "normal") and (" [" .. tier:upper() .. "]") or ""
    local sniperOn = (F.smartBannerSniper == true) and (banner == "standard")

    if sniperOn and tostring(O.targetMythicCombo or "") == "dark_light_any" then
        local dlCount = countOwnedDarkLightLegPlus(data)
        if dlCount < 4 then
            local didEarly = false
            for burst = 1, 20 do
                dlCount = countOwnedDarkLightLegPlus(data)
                if dlCount >= 4 then break end
                local curGems = tonumber(rawget(data, "gems")) or gems
                local avail = curGems - keep
                local pullSize = (avail >= 5000) and 50 or 10
                local minCost = getSummonCost(pullSize, "standard", "normal")
                if avail < minCost or (budget > 0 and LOOP.spentGems >= budget) then break end
                setSummonActivity("Early Summon x" .. pullSize .. " (DL " .. dlCount .. "/4)")
                local ok, res = invokeRollFast(pullSize, nil, "normal")
                if not ok then
                    logBot("Early Roll(" .. pullSize .. ", DL=" .. dlCount .. "/4) paused -> " .. serializeShort(res))
                    task.wait(0.55)
                    break
                end
                LOOP.spentGems += minCost
                gems = curGems - minCost
                didEarly = true
                markNewSummonedSecrets(data, res)
                if burst == 1 or burst % 5 == 0 then
                    logBot("Early Roll(" .. pullSize .. ", DL=" .. dlCount .. "/4) #" .. burst .. " OK")
                end
                task.wait(getSummonWait(pullSize))
            end
            if didEarly then
                syncBestTeam(data)
                if isKaitunV2 then doLevelAndAwaken(data) end
            end
            return
        end

        ensureWornGearUp5(data)
        gems = tonumber(rawget(data, "gems")) or gems

        local feat = tostring(RS:GetAttribute("FeaturedMythic") or ""):lower()
        local featNext = tostring(RS:GetAttribute("FeaturedNext") or ""):lower()
        local reqSize = getRequestedPullSize()
        local minUnitCost = getSummonCost((reqSize == 1) and 1 or 10, "standard", tier)
        if #feat > 0 and isDarkLightElem(feat) then
            if gems - keep >= minUnitCost and (targetPwr <= 0 or curPwr < targetPwr) and (budget <= 0 or LOOP.spentGems < budget) then
                local didAny = false
                for burst = 1, 40 do
                    local curGems = tonumber(rawget(data, "gems")) or gems
                    local avail = curGems - keep
                    if avail < minUnitCost then break end
                    if budget > 0 and LOOP.spentGems >= budget then break end
                    local liveFeat = tostring(RS:GetAttribute("FeaturedMythic") or ""):lower()
                    if liveFeat ~= feat then break end
                    local cost50 = getSummonCost(50, "standard", tier)
                    local cost10 = getSummonCost(10, "standard", tier)
                    local pSize = (reqSize == 50 and avail >= cost50) and 50 or ((reqSize >= 10 and avail >= cost10) and 10 or 1)
                    local pCost = getSummonCost(pSize, "standard", tier)
                    if avail < pCost then break end
                    setSummonActivity("DL Banner x" .. pSize .. tierTag .. " (" .. prettyName(feat) .. ")")
                    local ok, res = invokeRollFast(pSize, nil, tier)
                    if not ok then
                        logBot("DL Banner Roll(" .. pSize .. "," .. feat .. "," .. tier .. ") paused -> " .. serializeShort(res))
                        task.wait(0.55)
                        break
                    end
                    LOOP.spentGems += pCost
                    gems = curGems - pCost
                    didAny = true
                    markNewSummonedSecrets(data, res)
                    if burst == 1 or burst % 10 == 0 then
                        logBot("DL Banner Roll(" .. pSize .. "," .. feat .. "," .. tier .. ") #" .. burst .. " OK")
                    end
                    task.wait(getSummonWait(pSize))
                end
                if didAny then
                    syncBestTeam(data)
                    doLevelAndAwaken(data)
                end
            end
        else
            local holdSig = "DL|" .. feat .. "|" .. featNext
            if lastSniperHoldSig ~= holdSig then
                lastSniperHoldSig = holdSig
                logBot("Dark/Light Banner Filter: holding Gems (Featured=" .. (feat ~= "" and feat or "?") .. ", Next=" .. (featNext ~= "" and featNext or "?") .. ")")
            end
        end
        return
    end

    if sniperOn then
        local comboKey = tostring(O.targetMythicCombo or "brothers_nazarick")
        local targets = SNIPER_TARGETS[comboKey] or SNIPER_TARGETS.brothers_nazarick
        local missing, missingSet, ownedTargetCount = {}, {}, 0
        for _, hid in ipairs(targets) do
            if isHeroOwned(data, hid) then
                ownedTargetCount += 1
            else
                table.insert(missing, hid)
                missingSet[hid] = true
            end
        end
        local needGoal = (comboKey == "any_missing") and 4 or #targets
        local legPlusCount = countOwnedLegPlus(data)

        if ownedTargetCount >= needGoal then
            local doneSig = "DONE:" .. comboKey
            if lastSniperHoldSig ~= doneSig then
                lastSniperHoldSig = doneSig
                logBot("Banner Sniper COMPLETE (" .. ownedTargetCount .. "/" .. needGoal .. " target Mythics owned) -> holding all Gems!")
            end
        elseif curPwr < 20000 and legPlusCount < 4 then
            local didEarly = false
            for burst = 1, 15 do
                local curGems = tonumber(rawget(data, "gems")) or gems
                local avail = curGems - keep
                local pullSize = (avail >= 5000) and 50 or 10
                local minCost = getSummonCost(pullSize, "standard", "normal")
                if avail < minCost or (budget > 0 and LOOP.spentGems >= budget) then break end
                setSummonActivity("Early Summon x" .. pullSize)
                local ok, res = invokeRollFast(pullSize, nil, "normal")
                if not ok then
                    task.wait(0.55)
                    break
                end
                LOOP.spentGems += minCost
                gems = curGems - minCost
                didEarly = true
                markNewSummonedSecrets(data, res)
                if burst == 1 or burst % 5 == 0 then
                    logBot("Early Roll(" .. pullSize .. ", standard) #" .. burst .. " OK")
                end
                task.wait(getSummonWait(pullSize))
            end
            if didEarly then syncBestTeam(data) end
        else
            local feat = tostring(RS:GetAttribute("FeaturedMythic") or ""):lower()
            local featNext = tostring(RS:GetAttribute("FeaturedNext") or ""):lower()
            local useBanner, activeTarget = nil, nil
            if #feat > 0 and missingSet[feat] then
                useBanner = "standard"
                activeTarget = feat
            elseif comboKey == "clover_brothers" and (missingSet["antimagic"] or missingSet["windspirit"]) then
                useBanner = "cloverrivals"
                activeTarget = missingSet["antimagic"] and "antimagic" or "windspirit"
            end
            local reqSize = getRequestedPullSize()
            local minUnitCost = useBanner and getSummonCost((reqSize == 1) and 1 or 10, useBanner, tier) or 1000
            if useBanner and gems - keep >= minUnitCost and (budget <= 0 or LOOP.spentGems < budget) then
                for burst = 1, 40 do
                    local curGems = tonumber(rawget(data, "gems")) or gems
                    local avail = curGems - keep
                    if avail < minUnitCost then break end
                    if budget > 0 and LOOP.spentGems >= budget then break end
                    if activeTarget and isHeroOwned(data, activeTarget) then break end
                    if useBanner == "standard" then
                        local liveFeat = tostring(RS:GetAttribute("FeaturedMythic") or ""):lower()
                        if liveFeat ~= feat then break end
                    end
                    local cost50 = getSummonCost(50, useBanner, tier)
                    local cost10 = getSummonCost(10, useBanner, tier)
                    local pSize = (reqSize == 50 and avail >= cost50) and 50 or ((reqSize >= 10 and avail >= cost10) and 10 or 1)
                    local pCost = getSummonCost(pSize, useBanner, tier)
                    if avail < pCost then break end
                    setSummonActivity("Sniper x" .. pSize .. tierTag .. " (" .. prettyName(activeTarget or useBanner) .. ")")
                    local ok, res = invokeRollFast(pSize, useBanner, tier)
                    if not ok then
                        logBot("Sniper Roll(" .. pSize .. "," .. useBanner .. "," .. tier .. ") paused -> " .. serializeShort(res))
                        task.wait(0.55)
                        break
                    end
                    LOOP.spentGems += pCost
                    gems = curGems - pCost
                    markNewSummonedSecrets(data, res)
                    if burst == 1 or burst % 10 == 0 then
                        logBot("Sniper Roll(" .. pSize .. "," .. useBanner .. "," .. tier .. " -> " .. tostring(activeTarget) .. ") #" .. burst .. " OK")
                    end
                    task.wait(getSummonWait(pSize))
                    if activeTarget and (isHeroOwned(data, activeTarget) or rollResultHasHero(res, activeTarget)) then
                        logBot("Banner Sniper HIT! Got " .. tostring(activeTarget) .. " -> stopping pull & equipping combo!")
                        syncBestTeam(data)
                        break
                    end
                end
            elseif not useBanner then
                local holdSig = feat .. "|" .. featNext .. "|" .. table.concat(missing, ",")
                if lastSniperHoldSig ~= holdSig then
                    lastSniperHoldSig = holdSig
                    logBot("Banner Sniper: holding Gems (Featured=" .. (feat ~= "" and feat or "?") .. ", Next=" .. (featNext ~= "" and featNext or "?") .. ", Need=" .. table.concat(missing, ",") .. ")")
                end
            end
        end
        return
    end

    -- Early-game Standard Normal warm-up for Kaitun accounts before spending on limited/high-tier banners
    if (isKaitun or isKaitunV2) and not isEndgame and (banner ~= "standard" or tier ~= "normal") then
        local legCnt = countOwnedLegPlus(data)
        if legCnt < 4 then
            local didEarly = false
            for burst = 1, 20 do
                legCnt = countOwnedLegPlus(data)
                if legCnt >= 4 then break end
                local curGems = tonumber(rawget(data, "gems")) or gems
                local avail = curGems - keep
                local eSize = (avail >= 5000) and 50 or 10
                local eCost = getSummonCost(eSize, "standard", "normal")
                if avail < eCost or (budget > 0 and LOOP.spentGems >= budget) then break end
                setSummonActivity("Early Standard x" .. eSize .. " (Leg+ " .. legCnt .. "/4)")
                local ok, res = invokeRollFast(eSize, nil, "normal")
                if not ok then
                    logBot("Early Standard Roll(" .. eSize .. ", Leg+=" .. legCnt .. "/4) paused -> " .. serializeShort(res))
                    task.wait(0.55)
                    break
                end
                LOOP.spentGems += eCost
                gems = curGems - eCost
                didEarly = true
                markNewSummonedSecrets(data, res)
                if burst == 1 or burst % 5 == 0 then
                    logBot("Early Standard Roll(" .. eSize .. ", Leg+=" .. legCnt .. "/4 -> target " .. banner .. ") #" .. burst .. " OK")
                end
                task.wait(getSummonWait(eSize))
            end
            if didEarly then
                syncBestTeam(data)
                if isKaitunV2 then doLevelAndAwaken(data) end
            end
            if countOwnedLegPlus(data) < 4 then return end
            gems = tonumber(rawget(data, "gems")) or gems
        end
    end

    if isKaitunV2 then
        ensureWornGearUp5(data)
        gems = tonumber(rawget(data, "gems")) or gems
    end

    -- Target banner & tier pull (honors exact Pull Size: x50 / x10 / x1)
    local pullSize = getRequestedPullSize()
    local minCost = getSummonCost(pullSize, banner, tier)
    local waitSec = getSummonWait(pullSize)
    local maxBurst = (isKaitunV2 and pullSize >= 10) and 25 or 10
    local didAnyPull = false
    for burst = 1, maxBurst do
        local curGems = tonumber(rawget(data, "gems")) or gems
        local livePwr = getCurrentPower(data)
        if curGems - keep < minCost then break end
        if targetPwr > 0 and livePwr >= targetPwr then break end
        if budget > 0 and LOOP.spentGems >= budget then break end
        local bLbl = (banner ~= "standard") and (" (" .. banner .. ")") or ""
        setSummonActivity("Summon x" .. pullSize .. tierTag .. bLbl)
        local ok, res = invokeRollFast(pullSize, banner, tier)
        if not ok then
            logBot("Roll(" .. pullSize .. "," .. banner .. "," .. tier .. ") paused -> " .. serializeShort(res))
            task.wait(0.55)
            break
        end
        LOOP.spentGems += minCost
        gems = curGems - minCost
        didAnyPull = true
        markNewSummonedSecrets(data, res)
        if burst == 1 or burst % 10 == 0 then
            logBot("Roll(" .. pullSize .. "," .. banner .. "," .. tier .. ") #" .. burst .. " OK (cost=" .. tostring(minCost) .. ", pwr=" .. tostring(livePwr) .. ")")
        end
        task.wait(waitSec)
    end
    if didAnyPull then
        syncBestTeam(data)
        if isKaitunV2 then doLevelAndAwaken(data) end
    end
end

local function doBattleStep(data, now)
    -- 0) Bulletproof Fast Raid Win Detector via Replicator data.raidWins increment (even if Party/Battle event missed!)
    if BATTLE_STATE.kind == "raid" and BATTLE_STATE.inSpecial then
        local rNow = tonumber(rawget(data, "raidWins")) or tonumber(rawget(data, "raids")) or 0
        if rNow > (BATTLE_STATE.raidsBefore or 0) then
            BATTLE_STATE.raidsBefore = rNow
            onRaidResultSignal(true, "raidWins")
        end
    end

    -- 1) Detect Story win OR silent loss/timeout (even if Battle payload omits win=false!)
    if BATTLE_STATE.kind == "story" and (BATTLE_STATE.storyStage or 0) > 0 then
        local cNow = getHighestCleared(getStoryTableForDiff(data, BATTLE_STATE.storyDiff))
        if BATTLE_STATE.inSpecial then
            if not BATTLE_STATE.storyIsFallback and cNow >= BATTLE_STATE.storyStage then
                -- Cleared push stage! Reset loss streak and immediately push next stage!
                BATTLE_STATE.inSpecial = false
                BATTLE_STATE.untilAt = 0
                BATTLE_STATE.storyLossStreak = 0
                BATTLE_STATE.storyFallbackUntil = 0
            elseif now >= BATTLE_STATE.untilAt then
                -- Timed out without clearing -> count as Story loss/stall!
                BATTLE_STATE.inSpecial = false
                BATTLE_STATE.untilAt = 0
                if not BATTLE_STATE.storyIsFallback and cNow <= BATTLE_STATE.storyClearedBefore then
                    BATTLE_STATE.storyLossStreak += 1
                    if BATTLE_STATE.storyLossStreak >= 2 then
                        local curPwr = getCurrentPower(data)
                        BATTLE_STATE.storyFallbackUntil = now + 180
                        BATTLE_STATE.storyFallbackPower = curPwr
                        local kN = getHighestCleared(rawget(data, "story"))
                        local _, has2Eq = getTeamMinEpicGearCount(data)
                        local fbLabel = (isKaitunV2 and kN >= 5 and not has2Eq)
                            and ("Boss " .. stageLabel(math.floor(kN / 5) * 5))
                            or "Infinity Wave"
                        logBot("Story " .. stageLabel(BATTLE_STATE.storyStage) .. " gagal/stuck " .. BATTLE_STATE.storyLossStreak .. "x (Pwr " .. curPwr .. ") -> Fallback " .. fbLabel .. " 3m / Pwr +15%")
                    else
                        logBot("Story " .. stageLabel(BATTLE_STATE.storyStage) .. " belum clear (percobaan 1/2) -> coba sekali lagi")
                    end
                end
            end
        end
    end

    -- 2) Early wake-up from Story Fallback if team Power grew >= +15%!
    if BATTLE_STATE.storyFallbackUntil > now then
        local curPwr = getCurrentPower(data)
        if BATTLE_STATE.storyFallbackPower > 0 and curPwr >= math.floor(BATTLE_STATE.storyFallbackPower * 1.15) then
            BATTLE_STATE.storyFallbackUntil = 0
            BATTLE_STATE.storyLossStreak = 0
            BATTLE_STATE.storyIsFallback = false
            logBot("Power naik +15% (" .. BATTLE_STATE.storyFallbackPower .. " -> " .. curPwr .. ") -> Retry Push Story!")
        end
    elseif BATTLE_STATE.storyFallbackUntil > 0 and now >= BATTLE_STATE.storyFallbackUntil then
        BATTLE_STATE.storyFallbackUntil = 0
        BATTLE_STATE.storyLossStreak = 0
        BATTLE_STATE.storyIsFallback = false
        logBot("Cooldown Story Fallback selesai -> Retry Push Story!")
    end

    local isFastRaidPhase = BATTLE_STATE.raidFastRequeue and (
        primaryMode == "Raid Focus"
        or primaryMode == "Fast Gems"
        or (isKaitunV2 and getPlayerLevel(data) >= 55)
    )
    local isFastStoryPush = (BATTLE_STATE.kind == "story" and not BATTLE_STATE.inSpecial and now >= BATTLE_STATE.storyFallbackUntil)
    local minGap = isFastRaidPhase and 0.25 or (isFastStoryPush and 1.0 or ((primaryMode == "Raid Focus" or primaryMode == "Fast Gems" or isKaitun) and 5 or 10))
    local readyForBattle = (not BATTLE_STATE.inSpecial) or (now >= BATTLE_STATE.untilAt)
    local canStart = (now - joinedAt >= 6) and readyForBattle and (now - LOOP.lastBattleStartAt >= minGap)

    if not canStart then
        if currentActivity:sub(1, 7) == "Booting" or currentActivity:sub(1, 8) == "Starting" or currentActivity == "Equip Best Team" then
            local w = math.floor(tonumber(rawget(data, "wave")) or 1)
            currentActivity = "Fighting Wave " .. tostring(w)
        end
        return
    end

    -- Reset storyFailCount automatically after cooldown so growing accounts retry Story
    if LOOP.storyFailCount >= 3 and now >= BATTLE_STATE.storyRetryAfter then
        LOOP.storyFailCount = 0
    end

    local started = false

    if isKaitun then
        local kLv = getPlayerLevel(data)
        local kPwr = getCurrentPower(data)
        local kNorm = getHighestCleared(rawget(data, "story"))
        local kHard = getHighestCleared(rawget(data, "storyHard"))
        local w = math.floor(tonumber(rawget(data, "wave")) or 1)
        local useDlCheck = (F.smartBannerSniper == true) and (tostring(O.summonBanner or "standard"):lower() == "standard") and (tostring(O.targetMythicCombo or "") == "dark_light_any")
        local dlCount = useDlCheck and countOwnedDarkLightLegPlus(data) or countOwnedLegPlus(data)
        local minPurpleGear, teamHas2PurpleEach = getTeamMinEpicGearCount(data)
        local kv2NeedStory = isKaitunV2 and not (isEndgame and kLv >= 55) and (dlCount < 4 or (F.autoGear and not teamHas2PurpleEach))
        local inStoryFallback = now < BATTLE_STATE.storyFallbackUntil

        if ((isKaitunV2 and kv2NeedStory) or (not isKaitunV2 and kLv < 15)) and kNorm < 65 and inStoryFallback then
            -- HYBRID SMART FALLBACK:
            -- If kNorm >= 5 & still need 2 Epic+ gear/unit -> farm highest cleared Boss Stage (1-5, 2-5, ...)
            -- Otherwise (kNorm < 5 or gear ready) -> farm Infinity Wave for fast XP/Gems/Summon!
            local remSec = math.max(1, math.ceil(BATTLE_STATE.storyFallbackUntil - now))
            if BATTLE_STATE.storyAuto then
                safeFire("Setting", "storyAuto", false)
                BATTLE_STATE.storyAuto = false
            end
            if not started and (now - LOOP.lastSideAt >= 60) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
            if not started and isKaitunV2 and kNorm >= 5 and not teamHas2PurpleEach then
                local bossStage = math.floor(kNorm / 5) * 5
                if tryStartStory(data, bossStage, "normal", true) then
                    started = true
                    currentActivity = "Fallback Boss " .. stageLabel(bossStage) .. " (Gear:" .. minPurpleGear .. "/2 · " .. remSec .. "s)"
                end
            end
            if not started then
                BATTLE_STATE.kind = "infinity"
                currentActivity = "Fallback Infinity W" .. w .. " (Retry " .. stageLabel(math.min(65, kNorm + 1)) .. " · " .. remSec .. "s)"
            end
        elseif ((isKaitunV2 and kv2NeedStory) or (not isKaitunV2 and kLv < 15)) and kNorm < 65 and LOOP.storyFailCount < 3 and now >= BATTLE_STATE.storyRetryAfter then
            -- Keep server storyAuto OFF during push so it never repeats 1-1; we explicitly push cleared+1!
            if BATTLE_STATE.storyAuto then
                safeFire("Setting", "storyAuto", false)
                BATTLE_STATE.storyAuto = false
            end
            if not started and (now - LOOP.lastSideAt >= 60) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
            if not started and tryStartStory(data) then
                started = true
                LOOP.storyFailCount = 0
                if isKaitunV2 then
                    currentActivity = (isEndgame and "Endgame P1 · Story " or "Kaitun v2 P1 · Story ") .. stageLabel(math.min(65, kNorm + 1)) .. " (DL:" .. dlCount .. "/4, Gear:" .. minPurpleGear .. "/2)"
                else
                    currentActivity = "Kaitun P1 · Story (" .. stageLabel(math.min(65, kNorm + 1)) .. " · Lv." .. kLv .. "/15)"
                end
            else
                LOOP.storyFailCount += 1
                if LOOP.storyFailCount >= 3 then
                    BATTLE_STATE.storyRetryAfter = now + 45
                end
            end
        elseif kLv < 55 then
            if BATTLE_STATE.storyAuto then
                safeFire("Setting", "storyAuto", false)
                BATTLE_STATE.storyAuto = false
            end
            if not started and (now - LOOP.lastSideAt >= 60) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
            if not started and kPwr >= 20000 and (now - LOOP.lastRaidAt >= 180) and tryStartRaid(data) then
                started = true
                LOOP.lastRaidAt = now
                currentActivity = (isEndgame and "Endgame · Early Raid Gear (Lv." or "Kaitun · Early Raid Gear (Lv.") .. kLv .. "/55)"
            end
            if not started then
                if w ~= LOOP.lastObservedWave then
                    LOOP.lastObservedWave = w
                    LOOP.lastWaveAdvanceAt = now
                elseif F.autoWaveStallReset ~= false and w > 10 and (now - LOOP.lastWaveAdvanceAt) >= 90 then
                    local snap = math.max(20, w - 5)
                    safeFire("Setting", "opt", "waveReset", snap)
                    logBot("Kaitun P2 stall at W" .. w .. " -> reset cap W" .. snap)
                    LOOP.lastWaveAdvanceAt = now
                end
                currentActivity = (isEndgame and "Endgame · Infinity Lv." or (isKaitunV2 and "Kaitun v2 · Infinity Lv." or "Kaitun P2 · Leveling Lv.")) .. kLv .. "/55 (W" .. w .. ")"
            end
        elseif not isKaitunV2 and kHard < 65 and kPwr >= 60000 and LOOP.storyFailCount < 2 then
            if not started and (now - LOOP.lastSideAt >= 45) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
            if not started and tryStartBossRush(data) then started = true end
            if not started and (now - LOOP.lastArenaAt >= 150) and tryStartArena() then started = true; LOOP.lastArenaAt = now end
            if not started and tryStartStory(data) then
                started = true
                currentActivity = "Kaitun P3 · Story Push (Lv." .. kLv .. ")"
            else
                LOOP.storyFailCount += 1
            end
        elseif isKaitunV2 then
            if not started and (now - LOOP.lastSideAt >= 60) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
            if not started and tryStartRaid(data) then started = true; LOOP.lastRaidAt = now end
            if not started then
                currentActivity = (isEndgame and "Endgame · Spam Raid + Summon (Lv." or "Kaitun v2 · Spam Raid + Summon (Lv.") .. kLv .. ")"
            end
        else
            if not started and (now - LOOP.lastSideAt >= 45) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
            if not started and (now - LOOP.lastGuildBossAt >= 240) and tryStartGuildBoss(data) then started = true; LOOP.lastGuildBossAt = now end
            if not started and tryStartBossRush(data) then started = true end
            if not started and (now - LOOP.lastArenaAt >= 150) and tryStartArena() then started = true; LOOP.lastArenaAt = now end
            if not started and tryStartRaid(data) then started = true; LOOP.lastRaidAt = now end
            if not started then
                currentActivity = "Kaitun P4 · Endgame Raid/Gems (W" .. w .. ")"
            end
        end
    elseif primaryMode == "Raid Focus" then
        if not started and (now - LOOP.lastSideAt >= 60) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
        if not started and tryStartRaid(data) then started = true; LOOP.lastRaidAt = now end
        if not started and tryStartStory(data) then started = true end
    elseif primaryMode == "Fast Gems" then
        if not started and (now - LOOP.lastSideAt >= 45) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
        if not started and (now - LOOP.lastGuildBossAt >= 240) and tryStartGuildBoss(data) then started = true; LOOP.lastGuildBossAt = now end
        if not started and tryStartBossRush(data) then started = true end
        if not started and (now - LOOP.lastArenaAt >= 150) and tryStartArena() then started = true; LOOP.lastArenaAt = now end
        if not started and tryStartRaid(data) then started = true; LOOP.lastRaidAt = now end
        if not started and LOOP.storyFailCount < 2 then
            if tryStartStory(data) then started = true else LOOP.storyFailCount += 1 end
        end
        if not started then
            local w = math.floor(tonumber(rawget(data, "wave")) or 1)
            currentActivity = "Fast Gems · Infinity W" .. tostring(w)
        end
    elseif primaryMode == "Story Push" then
        if now < BATTLE_STATE.storyFallbackUntil then
            local w = math.floor(tonumber(rawget(data, "wave")) or 1)
            local remSec = math.max(1, math.ceil(BATTLE_STATE.storyFallbackUntil - now))
            BATTLE_STATE.kind = "infinity"
            currentActivity = "Story Fallback · Infinity W" .. tostring(w) .. " (Retry " .. remSec .. "s)"
        else
            if not started and tryStartStory(data) then started = true end
        end
    elseif primaryMode == "Fast Level (Infinity)" or primaryMode == "Infinite Wave" or primaryMode == "Secret Hunt" then
        local w = math.floor(tonumber(rawget(data, "wave")) or 1)
        if w ~= LOOP.lastObservedWave then
            LOOP.lastObservedWave = w
            LOOP.lastWaveAdvanceAt = now
        elseif F.autoWaveStallReset ~= false and w > 10 and (now - LOOP.lastWaveAdvanceAt) >= 90 then
            local snap = math.max(20, w - 5)
            safeFire("Setting", "opt", "waveReset", snap)
            logBot("Wave stall detected at W" .. tostring(w) .. " (>90s) -> reset cap set to W" .. tostring(snap))
            LOOP.lastWaveAdvanceAt = now
        end
        local tag = primaryMode == "Fast Level (Infinity)" and "Fast Level · W"
            or (primaryMode == "Secret Hunt" and "Secret Hunt · W" or "Infinite Wave · W")
        currentActivity = tag .. tostring(w)
    elseif primaryMode == "Events & Rush" then
        if not started and (now - LOOP.lastSideAt >= 45) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
        if not started and (now - LOOP.lastGuildBossAt >= 240) and tryStartGuildBoss(data) then started = true; LOOP.lastGuildBossAt = now end
        if not started and tryStartBossRush(data) then started = true end
        if not started and (now - LOOP.lastSideAt >= 35) and tryStartElemRush(data) then started = true; LOOP.lastSideAt = now end
        if not started and (now - LOOP.lastArenaAt >= 150) and tryStartArena() then started = true; LOOP.lastArenaAt = now end
        if not started and (now - LOOP.lastRaidAt >= 45) and tryStartRaid(data) then started = true; LOOP.lastRaidAt = now end
        if not started and tryStartStory(data) then started = true end
    else
        local raidInt = math.max(15, tonumber(T.raidIntervalSec) or 60)
        if not started and (now - LOOP.lastSideAt >= 45) and tryStartWorldBoss() then started = true; LOOP.lastSideAt = now end
        if not started and (now - LOOP.lastGuildBossAt >= 300) and tryStartGuildBoss(data) then started = true; LOOP.lastGuildBossAt = now end
        if not started and tryStartBossRush(data) then started = true end
        if not started and (now - LOOP.lastSideAt >= 40) and tryStartElemRush(data) then started = true; LOOP.lastSideAt = now end
        if not started and (now - LOOP.lastArenaAt >= 180) and tryStartArena() then started = true; LOOP.lastArenaAt = now end
        if not started and (now - LOOP.lastRaidAt >= raidInt) and tryStartRaid(data) then started = true; LOOP.lastRaidAt = now end
        if not started and tryStartStory(data) then started = true end
    end

    if started then
        LOOP.lastBattleStartAt = now
        BATTLE_STATE.inSpecial = true
        BATTLE_STATE.untilAt = now + ((BATTLE_STATE.kind == "story") and 60 or 45)
    end
end

-- ============================================================================
-- PARALLEL SUMMON WORKER (Summons continuously in background WHILE Raiding!)
-- ============================================================================
task.spawn(function()
    task.wait(2)
    while _G.__NAATH_GEN == _HOT.gen do
        if data then
            pcall(doSummonStep, data)
        end
        task.wait(1.2)
    end
end)

-- ============================================================================
-- MAIN LOOP (Battle, Fast Raid Re-Queue, Auction Sniper, Maintenance)
-- ============================================================================
while _G.__NAATH_GEN == _HOT.gen do
    if not data then data = getData() end
    local now = os.clock()

    if data then
        if now - LOOP.lastClaimAt >= 60 then
            LOOP.lastClaimAt = now
            doAutoRedeemCodes(data)
            doClaimsAndDaily(data)
            if F.autoOpenWbBags ~= false and (tonumber(rawget(data, "wbBags")) or 0) > 0 then
                safeInvoke("WorldBoss", "openbag")
            end
            doGuildMaintenance(data)
        end

        local maintInterval = (isKaitunV2 and getCurrentPower(data) < 200000) and 45 or 90
        if now - LOOP.lastMaintAt >= maintInterval then
            LOOP.lastMaintAt = now
            syncBestTeam(data)
            doLevelAndAwaken(data)
            doGearAndBlacksmith(data)
            doCrest(data)
            doPets(data)
            doRamen(data)
            doTavern(data)
            doBondFocus(data)
        end

        doAuctionHouse(data)
        doBattleStep(data, now)
    end

    local loopWait = (BATTLE_STATE.raidFastRequeue and BATTLE_STATE.kind == "raid") and 0.3 or DELAY
    task.wait(loopWait)
end
