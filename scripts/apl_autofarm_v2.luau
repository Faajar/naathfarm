-- ============================================================================
-- NaathFarm — Anime Pixel Legends Full Auto-Farm v2.5 (Pro Pure-Remote)
-- Supports ALL 8 Game Settings categories:
--   General & Farm Priority | Story & Wave Reset | Raid (Bosses, Difficulty, Party)
--   World Boss, Boss Rush, Elem Rush, Arena | Summon (Banners) & Team
--   Gear Upgrade/Reforge/Salvage & Crests | Pets Hatch/Fuse/Sell | Guild/Tavern/Ramen
-- Ultra-Low RAM (~44-50 MB/tab with ROVE_NO_GAME_SCRIPTS=1, ~0% CPU steady-state).
-- ============================================================================
local Players = game:GetService("Players")
local RS = game:GetService("ReplicatedStorage")
local lp = Players.LocalPlayer

local SETTINGS = NAATH_SETTINGS or { features = {}, options = {}, tuning = {} }
local F = SETTINGS.features or {}
local O = SETTINGS.options or {}
local T = SETTINGS.tuning or {}
local DELAY = math.max(0.8, tonumber(T.actionDelaySec) or 1.5)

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
_regList("Mythic", "antimagic,ashknight,elias,firefoot,flamemask,hawk,herohunter,knight,overseer,pride,shadow,sorcerer,swordsman,tempest,windspirit")
_regList("Secret", "despair,finalmoonfang,herox,lioness,moonfang")
_regList("Divine", "soulking")

local RARITY_RANK = { Common = 1, Uncommon = 2, Rare = 3, Epic = 4, Legendary = 5, Mythic = 6, Secret = 7, Divine = 8 }
local RARITY_BY_NUM = { [1] = "Common", [2] = "Uncommon", [3] = "Rare", [4] = "Epic", [5] = "Legendary", [6] = "Mythic", [7] = "Secret", [8] = "Divine" }
local GEAR_RAR_NUM = { Common = 1, Uncommon = 2, Rare = 2, Epic = 3, Legendary = 4, Mythic = 5, Secret = 6, Divine = 7 }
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
    antimagic = "dark", archdevil = "dark", avenger = "dark", curse = "dark", hawk = "dark", moonfang = "dark", overseer = "dark", shadow = "dark", shieldhero = "dark", sorcerer = "dark", swordsman = "dark", tyrant = "dark", valkyrie = "dark", wolf = "dark",
    checker = "fire", firefoot = "fire", flamemask = "fire", flamepillar = "fire", lioness = "fire", pride = "fire", sunblade = "fire",
    frost = "water", namek = "water", slayer = "water", tempest = "water", watergod = "water",
    blossom = "nature", captain = "nature", chise = "nature", elias = "nature", reindeer = "nature", windspirit = "nature",
}
-- Dynamically load ALL 70+ official hero elements straight from RS.Shared.Elements when available
local function loadOfficialElements()
    local shared = RS:FindFirstChild("Shared")
    local mod = shared and shared:FindFirstChild("Elements")
    if mod then
        local ok, tbl = pcall(require, mod)
        if ok and type(tbl) == "table" and type(tbl.Chars) == "table" then
            for hid, el in pairs(tbl.Chars) do
                if type(hid) == "string" and type(el) == "string" then
                    HERO_ELEM[hid:lower()] = el:lower()
                end
            end
        end
    end
end
pcall(loadOfficialElements)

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
local directData = { _synced = false }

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
                local cur = directData
                for i = 2, #op[2] - 1 do
                    local seg = op[2][i]
                    if type(cur[seg]) ~= "table" then cur[seg] = {} end
                    cur = cur[seg]
                end
                cur[op[2][#op[2]]] = op[3]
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
                        local wasSynced = directData._synced
                        if decodeReplicatorBuffer(a1) and not wasSynced then
                            local hCnt = 0
                            if type(directData.owned) == "table" then
                                for _ in pairs(directData.owned) do hCnt += 1 end
                            end
                            logBot("PlayerData v2.5 Synced | gems=" .. tostring(directData.gems) .. " heroes=" .. hCnt .. " bestW=" .. tostring(directData.best))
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
    if type(tbl) ~= "table" then return 0 end
    local n = 0
    for _, v in pairs(tbl) do
        if (type(v) == "number" and v > 0) or v == true then n += 1 end
    end
    return n
end

local function stageLabel(idx)
    idx = math.max(1, math.min(65, idx))
    return (math.floor((idx - 1) / 10) + 1) .. "-" .. (((idx - 1) % 10) + 1)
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

local battleRE = Remotes and Remotes:FindFirstChild("Battle")
if battleRE and battleRE.OnClientEvent then
    battleRE.OnClientEvent:Connect(function(payload)
        lastBattleEventAt = os.clock()
        battleCount += 1
        if type(payload) == "table" then
            -- Auto step-down Raid difficulty on loss (e.g. Abyss wipe -> Nightmare for 30m)
            if payload.win == false and (payload.kind == "raid" or payload.raid == true or currentActivity:sub(1, 5) == "Raid:") then
                if lastRaidDiffUsed > 1 and lastRaidDiffUsed <= raidDiffCap then
                    raidDiffCap = lastRaidDiffUsed - 1
                    raidFallbackUntil = os.clock() + 1800
                    logBot("Raid loss on " .. (RAID_DIFF_LABELS[lastRaidDiffUsed] or "?") .. " -> auto fallback to " .. (RAID_DIFF_LABELS[raidDiffCap] or "Normal") .. " (30m)")
                end
            end
            if F.autoBossRush and (payload.op == "rushchoice" or payload.rushchoice) then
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
            if payload.op == "offer" or payload.offer then
                task.spawn(function()
                    task.wait(0.4)
                    if F.fightSecretBoss or tostring(O.mode) == "Secret Hunt" then
                        safeInvoke("Secret", "fight")
                    else
                        safeInvoke("Secret", "ignore")
                    end
                end)
            end
        end
    end)
end

local function pushStats(data)
    if not data then
        report("Waiting Data...", "-", currentActivity)
        return
    end
    local gems = math.floor(tonumber(rawget(data, "gems")) or 0)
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

    local gearCounts, gearRar = {}, {}
    local gt = rawget(data, "gear")
    if type(gt) == "table" then
        for _, gv in pairs(gt) do
            if type(gv) == "table" and type(gv.t) == "string" then
                gearCounts[gv.t] = (gearCounts[gv.t] or 0) + 1
                local rn = tonumber(gv.r) or 5
                gearRar[gv.t] = RARITY_BY_NUM[rn + 1] or "Legendary"
            end
        end
    end
    local gearParts = {}
    for tid, cnt in pairs(gearCounts) do
        table.insert(gearParts, string.format('{"id":"%s","name":"%s","rarity":"%s","count":%d}', esc(tid), esc(prettyName(tid)), esc(gearRar[tid] or "Legendary"), cnt))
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

    local primaryStr = (heroesCount > 0)
        and string.format("%s | %d gems | %d heroes", storyTxt, gems, heroesCount)
        or string.format("%d gems | W%d | %d kills", gems, wave, kills)

    local extraJson = string.format(
        '{"gems":%d,"ore":%d,"wave":%d,"best_wave":%d,"story":%d,"kills":%d,"level":%d,"power":%d,"battles":%d,"heroes_count":%d,"mythic_plus":%d,"heroes":[%s],"gear":[%s],"pets":[%s],"items":{%s}}',
        gems, ore, wave, bestWave, storyTotal, kills, lvl, pwr, math.floor(battleCount), heroesCount, mythicPlus,
        table.concat(heroParts, ","),
        table.concat(gearParts, ","),
        table.concat(petParts, ","),
        table.concat(itemParts, ",")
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
local function isKaitunV2Mode()
    local m = tostring(O.mode or "")
    return m:find("v2") ~= nil or m:find("Fast Power") ~= nil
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
        -- Kaitun v2: Always prioritize Mythics first (no combo lock), and strongly prioritize Dark/Light element!
        if rnk == RARITY_RANK.Mythic then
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
    local cnt = 0
    for hid, entry in pairs(owned) do
        local rnk = RARITY_RANK[getHeroRarity(hid, entry)] or 3
        if rnk >= RARITY_RANK.Legendary and rnk <= RARITY_RANK.Mythic then cnt += 1 end
    end
    return cnt
end

local function countOwnedDarkLightLegPlus(data)
    local owned = data and rawget(data, "owned")
    if type(owned) ~= "table" then return 0 end
    local cnt = 0
    for hid, entry in pairs(owned) do
        local rnk = RARITY_RANK[getHeroRarity(hid, entry)] or 3
        if rnk >= RARITY_RANK.Legendary and rnk <= RARITY_RANK.Mythic and isDarkLightElem(hid) then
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
    for hid, entry in pairs(owned) do
        local rar = getHeroRarity(hid, entry)
        local rnk = RARITY_RANK[rar] or 3
        local sc = scoreHero(data, hid, entry, targetBossElem)
        local row = { id = hid, score = sc }
        table.insert(fallback, row)
        if rnk <= maxRank then
            table.insert(ranked, row)
            scoreById[hid] = sc
            eligibleSet[tostring(hid):lower()] = hid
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
            -- Always merge Dupes on active team heroes (even at Lv 100+, never on Secret/Divine!)
            if (F.useSecretDivine or not isSecretOrDivineHero(hid)) then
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
    if F.autoGear and gearCap > 0 then
        local team = getTeamArray(data)
        local ranked = {}
        for gid, gv in pairs(gearTbl) do
            if type(gv) == "table" and not wornSet[gid] and (tonumber(gv.r) or 1) <= gearCap then
                table.insert(ranked, { id = gid, score = scoreGear(gv), r = tonumber(gv.r) or 1 })
            end
        end
        table.sort(ranked, function(a, b) return a.score > b.score end)
        local rIdx = 1
        for _, hid in ipairs(team) do
            local slots = type(equipTbl[hid]) == "table" and equipTbl[hid] or {}
            if countTable(slots) < 2 and rIdx <= #ranked then
                local bestGid = ranked[rIdx].id
                rIdx += 1
                local ok, res = safeInvoke("Gear", "equip", hid, bestGid)
                if ok and type(res) == "table" and res.ok == true then
                    wornSet[bestGid] = true
                    table.insert(wornList, bestGid)
                    logBot("Gear equip " .. bestGid .. " (r=" .. tostring(ranked[rIdx - 1].r) .. ") -> " .. hid)
                    task.wait(0.3)
                end
            elseif rIdx <= #ranked then
                -- Both 2 slots filled: swap weakest worn piece if we have a stronger allowed unequipped piece
                local weakSlot, weakGid, weakScore = nil, nil, 9e18
                for sk, gid in pairs(slots) do
                    local sc = scoreGear(gearTbl[gid])
                    if sc < weakScore then weakScore = sc; weakSlot = sk; weakGid = gid end
                end
                if weakGid and ranked[rIdx].score > weakScore + 500 then
                    local bestGid = ranked[rIdx].id
                    rIdx += 1
                    local ok, res = safeInvoke("Gear", "equip", hid, bestGid)
                    if not (ok and type(res) == "table" and res.ok == true) and weakSlot then
                        safeInvoke("Gear", "unequip", hid, weakSlot)
                        task.wait(0.25)
                        ok, res = safeInvoke("Gear", "equip", hid, bestGid)
                    end
                    if ok and type(res) == "table" and res.ok == true then
                        wornSet[bestGid] = true
                        wornSet[weakGid] = nil
                        table.insert(wornList, bestGid)
                        logBot("Gear swap " .. bestGid .. " over " .. tostring(weakGid) .. " -> " .. hid)
                        task.wait(0.3)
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
            if type(gv) == "table" and gr >= refMinR and gr <= gearCap then
                local curLetter = getGearGradeLetter(gv)
                local curGradeRank = (curLetter and GRADE_RANK[curLetter]) or 2
                if curGradeRank < targetRank then
                    -- Try official one-shot server Auto-Reforge first: Gear("autoreforge", gid, "A")
                    local ok, res = safeInvoke("Gear", "autoreforge", gid, targetGrade)
                    if ok and type(res) == "table" and res.ok == true then
                        logBot("Gear autoreforge(" .. gid .. " -> >=" .. targetGrade .. ") OK: " .. serializeShort(res))
                        task.wait(0.4)
                    else
                        -- Fallback: single reforge roll + Equip.Grade comparison -> take/keep
                        local rok, rres = safeInvoke("Gear", "reforge", gid)
                        if rok and type(rres) == "table" and rres.ok == true then
                            local rolledObj = type(rres.s) == "table" and { t = gv.t, r = gv.r, l = gv.l, s = rres.s } or rres
                            local newLetter = getGearGradeLetter(rolledObj)
                            local newRank = (newLetter and GRADE_RANK[newLetter]) or 0
                            if newRank >= curGradeRank or rres.better == true then
                                safeInvoke("Gear", "take")
                                logBot("Gear reforge(" .. gid .. ") took " .. tostring(newLetter or "better"))
                            else
                                safeInvoke("Gear", "keep")
                            end
                            task.wait(0.35)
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
                logBot("Gear upgrade " .. cand.id .. " (r=" .. tostring(cand.r) .. ") -> +" .. tostring(res.l or (cand.l + 1)))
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
    -- Protects unworn Legendary dupes while worn Legendary+ gears are still < +10!
    -- Escalates to <=Legendary ONLY once all 8 worn slots (4 heroes x 2 slots) hit +10 OR bag >= 90/100!
    if F.autoSalvage then
        local maxRarName = tostring(O.salvageUpTo or "Epic")
        local maxRar = GEAR_RAR_NUM[maxRarName] or 3
        local totalBag = countTable(gearTbl)
        if kv2 and maxRar >= 3 then
            local _, has2Each = getTeamMinEpicGearCount(data)
            -- Keep unworn Epic dupes while team still wears Epic pieces < +10 (until full Legendary or bag >= 80/100)
            local hasUnmaxedEpic = false
            for _, gid in ipairs(wornList) do
                local gv = gearTbl[gid]
                if type(gv) == "table" and (tonumber(gv.r) or 1) == 3 and (tonumber(gv.l) or 0) < maxLv then
                    hasUnmaxedEpic = true
                    break
                end
            end
            if (not has2Each or hasUnmaxedEpic) and totalBag < 80 then
                maxRar = 2
                maxRarName = "Rare (Keeping Epic Dupes)"
            end
        end
        if F.smartSalvageLegend ~= false and maxRar < 4 then
            local team = getTeamArray(data)
            local teamSlotsNeeded = math.max(2, #team * 2)
            local wornLegMaxed = 0
            for _, hid in ipairs(team) do
                local slots = equipTbl[hid]
                if type(slots) == "table" then
                    for _, gid in pairs(slots) do
                        local gv = gearTbl[gid]
                        if type(gv) == "table" and (tonumber(gv.r) or 1) >= 4 and (tonumber(gv.l) or 0) >= maxLv then
                            wornLegMaxed += 1
                        end
                    end
                end
            end
            if wornLegMaxed >= teamSlotsNeeded or totalBag >= 90 then
                maxRar = 4
                maxRarName = "Legendary (Smart +10)"
            end
        end
        local toSalvage = 0
        for gid, gv in pairs(gearTbl) do
            if type(gv) == "table" and not wornSet[gid] and not gv.lk then
                if (tonumber(gv.r) or 1) <= maxRar then toSalvage += 1 end
            end
        end
        local minBatch = totalBag >= 85 and 1 or 5
        if toSalvage >= minBatch then
            local ok, res = safeInvoke("Gear", "salvageall", maxRar)
            if ok and type(res) == "table" and res.ok == true then
                logBot("Gear salvageall(<=" .. maxRarName .. ", bag=" .. totalBag .. ") -> " .. serializeShort(res))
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
        if F.smartSellLegendPets and hasMythicEquipped and maxRar < 4 then
            maxRar = 4
            sellLabel = "Legendary (Smart — Mythic Equipped)"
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

local codeState = {}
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

local officialMeta = nil
local officialEquip = nil
local function loadOfficialMeta()
    local shared = RS:FindFirstChild("Shared")
    if not officialMeta and shared then
        local mod = shared:FindFirstChild("Meta")
        if mod then
            local ok, tbl = pcall(require, mod)
            if ok and type(tbl) == "table" then officialMeta = tbl end
        end
    end
    if not officialEquip and shared then
        local emod = shared:FindFirstChild("Equip")
        if emod then
            local ok, tbl = pcall(require, emod)
            if ok and type(tbl) == "table" then officialEquip = tbl end
        end
    end
    return officialMeta
end
pcall(loadOfficialMeta)

local function getGearGradeLetter(gv)
    if type(gv) ~= "table" then return nil end
    if type(gv.grade) == "string" and #gv.grade > 0 then return gv.grade:upper() end
    if not officialEquip then pcall(loadOfficialMeta) end
    if officialEquip and type(officialEquip.Grade) == "function" then
        local ok, g = pcall(officialEquip.Grade, gv)
        if ok then
            if type(g) == "string" and #g > 0 then return g:upper() end
            if type(g) == "table" and type(g.id or g.name or g.letter) == "string" then
                return tostring(g.id or g.name or g.letter):upper()
            end
        end
    end
    return nil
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
        -- 1) Bulk Mission + Bonus claims
        local ok, res = safeInvoke("Claim", "all")
        if ok and type(res) == "table" and res.ok == true then logBot("Claim(all) OK") end
        local q = rawget(data, "quest")
        if type(q) == "table" and q.bonus == false then
            local bok, bres = safeInvoke("Claim", "bonus")
            if bok and type(bres) == "table" and bres.ok == true then logBot("Claim(bonus) OK") end
        end

        -- 2) Dynamic ALL Milestones & Achievements from official RS.Shared.Meta (covers Summon/5M Secret, Kill, Wave, Level, Raid, Index!)
        local meta = loadOfficialMeta()
        local claimedMs = rawget(data, "milestones")
        local claimedAch = rawget(data, "achievements") or rawget(data, "ach")
        local claimedAny = 0

        local function isMsDone(ms)
            if type(ms) ~= "table" or type(ms.id) ~= "string" then return false end
            if claimedLocalCache["ms:" .. ms.id] then return false end
            if type(claimedMs) == "table" and claimedMs[ms.id] == true then return false end
            if type(claimedAch) == "table" and claimedAch[ms.id] == true then return false end
            if meta and type(meta.MilestoneProgress) == "function" then
                local pok, cur, goal = pcall(meta.MilestoneProgress, data, ms)
                if pok and type(cur) == "number" and type(goal) == "number" and goal > 0 then
                    return cur >= goal
                end
            end
            return false
        end

        if meta then
            -- Scan Meta.Milestones (array or keyed table)
            if type(meta.Milestones) == "table" then
                for _, ms in pairs(meta.Milestones) do
                    if isMsDone(ms) then
                        local mok, mres = safeInvoke("Claim", "milestone", ms.id)
                        if not (mok and type(mres) == "table" and mres.ok == true) then
                            mok, mres = safeInvoke("Claim", "ach", ms.id)
                        end
                        if mok and type(mres) == "table" and mres.ok == true then
                            claimedLocalCache["ms:" .. ms.id] = true
                            claimedAny += 1
                            logBot("Claim Milestone(" .. tostring(ms.id) .. ") OK!")
                            if claimedAny >= 10 then break end
                        end
                        task.wait(0.2)
                    end
                end
            end
            -- Scan Meta.Achievements
            if type(meta.Achievements) == "table" and claimedAny < 12 then
                for _, ach in pairs(meta.Achievements) do
                    if isMsDone(ach) then
                        local aok, ares = safeInvoke("Claim", "ach", ach.id)
                        if not (aok and type(ares) == "table" and ares.ok == true) then
                            aok, ares = safeInvoke("Claim", "milestone", ach.id)
                        end
                        if not (aok and type(ares) == "table" and ares.ok == true) then
                            aok, ares = safeInvoke("Claim", "achievement", ach.id)
                        end
                        if aok and type(ares) == "table" and ares.ok == true then
                            claimedLocalCache["ms:" .. ach.id] = true
                            claimedAny += 1
                            logBot("Claim Achievement(" .. tostring(ach.id) .. ") OK!")
                            if claimedAny >= 12 then break end
                        end
                        task.wait(0.2)
                    end
                end
            end
            -- Scan Meta.IndexRewards
            if type(meta.IndexRewards) == "table" and claimedAny < 15 then
                local ownedCnt = countTable(rawget(data, "owned"))
                for _, idxR in pairs(meta.IndexRewards) do
                    if type(idxR) == "table" and type(idxR.id) == "string" then
                        local goal = tonumber(idxR.goal) or 999
                        local already = claimedLocalCache["ms:" .. idxR.id] or (type(claimedMs) == "table" and claimedMs[idxR.id] == true)
                        if not already and ownedCnt >= goal then
                            local iok, ires = safeInvoke("Claim", "milestone", idxR.id)
                            if iok and type(ires) == "table" and ires.ok == true then
                                claimedLocalCache["ms:" .. idxR.id] = true
                                claimedAny += 1
                                logBot("Claim Index(" .. tostring(idxR.id) .. ") OK!")
                            end
                            task.wait(0.2)
                        end
                    end
                end
            end
        end

        -- 3) Fallback Index Collection Milestones (own8..own80) when Shared.Meta isn't replicated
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

        -- 4) Claim Mailbox rewards every 3 minutes (WB rank, Guild rewards, event gifts)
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

    -- Option 2: Create solo lobby with exact boss + difficulty and start immediately
    local cok, cres = safeInvoke("Raid", "create", bid, diff)
    if cok and type(cres) == "table" and cres.ok == true then
        task.wait(0.35)
        local sok, sres = safeInvoke("Raid", "start")
        if sok and type(sres) == "table" and sres.ok == true then
            currentActivity = "Raid: " .. prettyName(bid) .. " (" .. diffName .. ")"
            logBot("Started Raid(" .. bid .. ", " .. diffName .. ")")
            return true
        end
    end
    return false
end

local function tryStartStory(data)
    if not F.autoStory then return false end
    local stageIdx, diff = resolveStoryTarget(data)
    currentActivity = "Story " .. diff:gsub("^%l", string.upper) .. " " .. stageLabel(stageIdx)
    local ok, res = safeInvoke("Story", "start", stageIdx, diff)
    logBot("Story(" .. stageIdx .. "," .. diff .. ") -> " .. serializeShort(res))
    return ok and type(res) == "table" and res.ok ~= false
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
-- STARTUP HANDSHAKE & SERVER SETTINGS SYNC
-- ============================================================================
report("Booting APL v2.7...", tostring(O.mode or "Auto Balanced"), "Syncing Data")
task.wait(4)
pcall(loadOfficialElements)
pcall(loadOfficialMeta)
local data = getData()
pushStats(data)
local primaryMode = tostring(O.mode or "Auto Balanced")
local isKaitun = primaryMode:find("Kaitun") ~= nil
local isKaitunV2 = primaryMode:find("v2") ~= nil or primaryMode:find("Fast Power") ~= nil
local isInfMode = (primaryMode == "Infinite Wave" or primaryMode == "Fast Level (Infinity)" or primaryMode == "Secret Hunt")
logBot("v2.7 active | mode=" .. primaryMode .. " | gearCap=" .. tostring(O.gearMaxEquipRarity or "Any") .. " | lv=" .. tostring(getPlayerLevel(data)) .. " | gems=" .. tostring(data and rawget(data, "gems")))

-- Push built-in server flags immediately
if F.auto2xSpeed then safeFire("Setting", "speed", 2) end
if F.keepAutoUltsOn then safeFire("Setting", "auto", true) end
if F.autoStory and primaryMode ~= "Raid Focus" and not isInfMode and not isKaitun then
    safeFire("Setting", "storyAuto", true)
elseif primaryMode == "Raid Focus" or isInfMode then
    safeFire("Setting", "storyAuto", false)
end
safeFire("Setting", "raidAuto", (F.autoRaid and F.raidAutoRepeat ~= false and not isInfMode) and true or false)
if F.autoBossRush and not isInfMode then safeFire("Setting", "opt", "rushAuto", true) end

-- Smart Wave Reset calculation (auto-tunes to ~65% of Best Wave in Fast Level / Fast Gems / Kaitun if waveResetAt == 0)
local waveResetVal = math.max(0, math.floor(tonumber(T.waveResetAt) or 0))
if waveResetVal == 0 and (primaryMode == "Fast Level (Infinity)" or primaryMode == "Fast Gems" or isKaitun) then
    local bw = data and tonumber(rawget(data, "best")) or 0
    if bw >= 50 then
        waveResetVal = math.clamp(math.floor(bw * 0.65), 40, 100)
    else
        waveResetVal = 65
    end
    logBot("Smart Wave Reset auto-tuned -> W" .. tostring(waveResetVal) .. " (bestW=" .. tostring(bw) .. ")")
end
safeFire("Setting", "opt", "waveReset", waveResetVal)
if F.fightSecretBoss or primaryMode == "Secret Hunt" then
    safeFire("Setting", "opt", "sbAuto", true)
    safeFire("Setting", "opt", "sbIgnore", false)
else
    safeFire("Setting", "opt", "sbAuto", false)
    safeFire("Setting", "opt", "sbIgnore", true)
end

-- Heartbeat TrackStats every 10s
task.spawn(function()
    while true do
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
-- MAIN LOOP (Mode-Aware Battle Priority + Non-Blocking Maintenance)
-- ============================================================================
local lastClaimAt = 0
local lastMaintAt = 0
local lastSideAt = 0
local lastBattleStartAt = 0
local lastGuildBossAt = 0
local lastArenaAt = 0
local lastRaidAt = 0
local spentGems = 0
local lastObservedWave = 0
local lastWaveAdvanceAt = os.clock()
local storyFailCount = 0

while true do
    if not data then data = getData() end
    local now = os.clock()

    if data then
        -- 1) AUTO SUMMON (Free daily pull + Banner pull respecting Keep/Power/Budget)
        if F.autoFreeSummon ~= false then
            local daily = rawget(data, "daily")
            if type(daily) == "table" and tonumber(daily.freeAt) and os.time() >= tonumber(daily.freeAt) then
                local ok, res = safeInvoke("Roll", "free")
                if ok and type(res) == "table" and res.ok == true then
                    logBot("Free x10 Summon claimed!")
                    task.wait(1)
                    syncBestTeam(data)
                end
            end
        end

        if F.autoSummon then
            local gems = tonumber(rawget(data, "gems")) or 0
            local keep = tonumber(T.gemsToKeep) or 0
            local targetPwr = tonumber(T.summonUntilPower) or 0
            local budget = tonumber(T.summonBudget) or 0
            local curPwr = getCurrentPower(data)
            local banner = tostring(O.summonBanner or "standard")
            local sniperOn = (F.smartBannerSniper == true)

            if sniperOn and tostring(O.targetMythicCombo or "") == "dark_light_any" then
                -- Kaitun v2 Dark/Light Mode:
                --   Early (< 4 Dark/Light Legend+): summon immediately (NO banner filter — Legendaries drop fast!)
                --   After 4 Dark/Light Legend+: ONLY burst Normal x50 when FeaturedMythic is Dark or Light (NO combo lock, unlimited toward 5M Secret!)
                local dlCount = countOwnedDarkLightLegPlus(data)
                if dlCount < 4 then
                    local pullSize = (gems - keep >= 5000) and 50 or 10
                    local minCost = (pullSize == 50) and 5000 or 1000
                    if gems - keep >= minCost and (budget <= 0 or spentGems < budget) then
                        currentActivity = "Early Summon x" .. pullSize .. " (DL " .. dlCount .. "/4)"
                        local ok, res = safeInvoke("Roll", pullSize)
                        logBot("Early Roll(" .. pullSize .. ", DL=" .. dlCount .. "/4) -> " .. serializeShort(res))
                        if ok and type(res) == "table" and res.ok ~= false then
                            spentGems += minCost
                            task.wait(1.15)
                            syncBestTeam(data)
                        end
                    end
                else
                    -- Ensure worn Epic+ gears get upgraded to +5 with Gems FIRST before dumping Gems into Dark/Light banner!
                    local needsGearUp5 = false
                    if F.autoUpgradeGear then
                        local gTbl = rawget(data, "gear")
                        local eTbl = rawget(data, "equip")
                        if type(gTbl) == "table" and type(eTbl) == "table" then
                            for _, hid in ipairs(getTeamArray(data)) do
                                local slots = eTbl[hid]
                                if type(slots) == "table" then
                                    for _, gid in pairs(slots) do
                                        local gv = gTbl[gid]
                                        if type(gv) == "table" and (tonumber(gv.r) or 1) >= 3 and (tonumber(gv.l) or 0) < 5 then
                                            needsGearUp5 = true
                                            break
                                        end
                                    end
                                end
                                if needsGearUp5 then break end
                            end
                        end
                    end
                    if needsGearUp5 then
                        doGearAndBlacksmith(data)
                        gems = tonumber(rawget(data, "gems")) or gems
                    end
                    local feat = tostring(RS:GetAttribute("FeaturedMythic") or ""):lower()
                    local featNext = tostring(RS:GetAttribute("FeaturedNext") or ""):lower()
                    if #feat > 0 and isDarkLightElem(feat) then
                        if gems - keep >= 1000 and (targetPwr <= 0 or curPwr < targetPwr) and (budget <= 0 or spentGems < budget) then
                            local didAny = false
                            for burst = 1, 12 do
                                local curGems = tonumber(rawget(data, "gems")) or gems
                                local avail = curGems - keep
                                if avail < 1000 then break end
                                if budget > 0 and spentGems >= budget then break end
                                local liveFeat = tostring(RS:GetAttribute("FeaturedMythic") or ""):lower()
                                if liveFeat ~= feat then break end
                                local pSize = (avail >= 5000) and 50 or 10
                                local pCost = (pSize == 50) and 5000 or 1000
                                currentActivity = "DL Banner x" .. pSize .. " (" .. prettyName(feat) .. ")"
                                local ok, res = safeInvoke("Roll", pSize)
                                if not (ok and type(res) == "table" and res.ok ~= false) then
                                    logBot("DL Banner Roll(" .. pSize .. "," .. feat .. ") stopped -> " .. serializeShort(res))
                                    break
                                end
                                spentGems += pCost
                                gems = curGems - pCost
                                didAny = true
                                if burst == 1 or burst % 5 == 0 then
                                    logBot("DL Banner Roll(" .. pSize .. "," .. feat .. ") #" .. burst .. " OK")
                                end
                                task.wait(1.15)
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
                end
            elseif sniperOn then
                local comboKey = tostring(O.targetMythicCombo or "brothers_nazarick")
                local targets = SNIPER_TARGETS[comboKey] or SNIPER_TARGETS.brothers_nazarick
                local missing = {}
                local missingSet = {}
                local ownedTargetCount = 0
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
                    -- All target combo Mythics already owned -> save 100% of Gems!
                    local doneSig = "DONE:" .. comboKey
                    if lastSniperHoldSig ~= doneSig then
                        lastSniperHoldSig = doneSig
                        logBot("Banner Sniper COMPLETE (" .. ownedTargetCount .. "/" .. needGoal .. " target Mythics owned) -> holding all Gems!")
                    end
                elseif curPwr < 20000 and legPlusCount < 4 then
                    -- Stage A: Early Lv 0 bootstrap (don't stall waiting for banner before having a 4-hero starter team)
                    local pullSize = (gems - keep >= 5000) and 50 or 10
                    local minCost = (pullSize == 50) and 5000 or 1000
                    if gems - keep >= minCost and (budget <= 0 or spentGems < budget) then
                        currentActivity = "Early Summon x" .. pullSize
                        local ok, res = safeInvoke("Roll", pullSize)
                        logBot("Early Roll(" .. pullSize .. ", standard) -> " .. serializeShort(res))
                        if ok and type(res) == "table" and res.ok ~= false then
                            spentGems += minCost
                            task.wait(1.15)
                            syncBestTeam(data)
                        end
                    end
                else
                    -- Stage B: Smart Banner Sniper (Normal 100-Gem x50 = 5,000 Gems ONLY when FeaturedMythic is a missing target!)
                    local feat = tostring(RS:GetAttribute("FeaturedMythic") or ""):lower()
                    local featNext = tostring(RS:GetAttribute("FeaturedNext") or ""):lower()
                    local useBanner = nil
                    local activeTarget = nil
                    if #feat > 0 and missingSet[feat] then
                        useBanner = "standard"
                        activeTarget = feat
                    elseif comboKey == "clover_brothers" and (missingSet["antimagic"] or missingSet["windspirit"]) then
                        useBanner = "cloverrivals"
                        activeTarget = missingSet["antimagic"] and "antimagic" or "windspirit"
                    end

                    if useBanner and gems - keep >= 1000 and (budget <= 0 or spentGems < budget) then
                        -- Burst Normal x50 (priority) with x10 fallback so even 1K-4.9K leftover Gems roll cleanly inside the 20m window
                        for burst = 1, 12 do
                            local curGems = tonumber(rawget(data, "gems")) or gems
                            local avail = curGems - keep
                            if avail < 1000 then break end
                            if budget > 0 and spentGems >= budget then break end
                            if activeTarget and isHeroOwned(data, activeTarget) then break end
                            if useBanner == "standard" then
                                local liveFeat = tostring(RS:GetAttribute("FeaturedMythic") or ""):lower()
                                if liveFeat ~= feat then break end
                            end
                            local pSize = (avail >= 5000) and 50 or 10
                            local pCost = (pSize == 50) and 5000 or 1000
                            currentActivity = "Sniper x" .. pSize .. " (" .. prettyName(activeTarget or useBanner) .. ")"
                            local ok, res
                            if useBanner ~= "standard" then
                                ok, res = safeInvoke("Roll", pSize, useBanner)
                            else
                                ok, res = safeInvoke("Roll", pSize)
                            end
                            if not (ok and type(res) == "table" and res.ok ~= false) then
                                logBot("Sniper Roll(" .. pSize .. "," .. useBanner .. ") stopped -> " .. serializeShort(res))
                                break
                            end
                            spentGems += pCost
                            gems = curGems - pCost
                            if burst == 1 or burst % 5 == 0 then
                                logBot("Sniper Roll(" .. pSize .. "," .. useBanner .. " -> " .. tostring(activeTarget) .. ") #" .. burst .. " OK")
                            end
                            task.wait(1.15)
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
            else
                -- Standard / Kaitun v2 Fast Power mode (Normal x50 = 5,000 Gems or x10 = 1,000 Gems)
                local pullSize = (O.summonSize == "x50" or (isKaitun and gems - keep >= 5000)) and 50 or 10
                local minCost = (pullSize == 50) and 5000 or 1000
                local maxBurst = (isKaitunV2 and pullSize == 50) and 10 or 1
                local didAnyPull = false
                for burst = 1, maxBurst do
                    local curGems = tonumber(rawget(data, "gems")) or gems
                    local livePwr = getCurrentPower(data)
                    if curGems - keep < minCost then break end
                    if targetPwr > 0 and livePwr >= targetPwr then break end
                    if budget > 0 and spentGems >= budget then break end
                    currentActivity = (isKaitunV2 and "Fast Power x" or "Summon x") .. pullSize .. (banner ~= "standard" and (" (" .. banner .. ")") or "")
                    local ok, res
                    if banner ~= "standard" and #banner > 0 then
                        ok, res = safeInvoke("Roll", pullSize, banner)
                    else
                        ok, res = safeInvoke("Roll", pullSize)
                    end
                    if not (ok and type(res) == "table" and res.ok ~= false) then
                        logBot("Roll(" .. pullSize .. "," .. banner .. ") stopped -> " .. serializeShort(res))
                        break
                    end
                    spentGems += minCost
                    gems = curGems - minCost
                    didAnyPull = true
                    if burst == 1 or burst % 5 == 0 then
                        logBot("Roll(" .. pullSize .. "," .. banner .. ") #" .. burst .. " OK (pwr=" .. tostring(livePwr) .. ")")
                    end
                    task.wait(1.15)
                end
                if didAnyPull then
                    syncBestTeam(data)
                    if isKaitunV2 then
                        doLevelAndAwaken(data)
                    end
                end
            end
        end

        -- 2) CLAIMS, CODES, DAILY & GUILD (every 60s)
        if now - lastClaimAt >= 60 then
            lastClaimAt = now
            doAutoRedeemCodes(data)
            doClaimsAndDaily(data)
            if F.autoOpenWbBags ~= false and (tonumber(rawget(data, "wbBags")) or 0) > 0 then
                safeInvoke("WorldBoss", "openbag")
            end
            doGuildMaintenance(data)
        end

        -- 3) UPGRADES, BLACKSMITH, CRESTS, PETS, RAMEN, TAVERN, BOND (45s in Kaitun v2 Power Rush, 90s otherwise)
        local maintInterval = (isKaitunV2 and getCurrentPower(data) < 200000) and 45 or 90
        if now - lastMaintAt >= maintInterval then
            lastMaintAt = now
            syncBestTeam(data)
            doLevelAndAwaken(data)
            doGearAndBlacksmith(data)
            doCrest(data)
            doPets(data)
            doRamen(data)
            doTavern(data)
            doBondFocus(data)
        end

        -- 4) MODE-AWARE BATTLE SCHEDULER (only starts when idle >= 15s so active fights never interrupt!)
        local idleFor = now - lastBattleEventAt
        local minGap = (primaryMode == "Raid Focus" or primaryMode == "Fast Gems" or isKaitun) and 12 or 20
        local canStart = (now - joinedAt >= 12) and (idleFor >= 15) and (now - lastBattleStartAt >= minGap)

        if canStart then
            local started = false

            if isKaitun then
                -- ================================================================
                -- KAITUN 4-PHASE FULL PROGRESSION (Lv 0 -> Lv 55 Codes -> Raid Meta)
                -- ================================================================
                local kLv = getPlayerLevel(data)
                local kPwr = getCurrentPower(data)
                local kNorm = getHighestCleared(rawget(data, "story"))
                local kHard = getHighestCleared(rawget(data, "storyHard"))
                local w = math.floor(tonumber(rawget(data, "wave")) or 1)

                local dlCount = countOwnedDarkLightLegPlus(data)
                local minPurpleGear, teamHas2PurpleEach = getTeamMinEpicGearCount(data)
                local kv2NeedStory = isKaitunV2 and (dlCount < 4 or not teamHas2PurpleEach)

                if ((isKaitunV2 and kv2NeedStory) or (not isKaitunV2 and kLv < 15)) and kNorm < 65 and storyFailCount < 3 then
                    -- PHASE 1:
                    --   Kaitun v2: Push Story Normal until 4 Dark/Light Legend+ heroes AND >= 2 Epic (Ungu) gear on each team hero!
                    --   Kaitun v1: Quick Early Story Push (Lv 0 -> Lv 15)
                    if not started and (now - lastSideAt >= 60) and tryStartWorldBoss() then started = true; lastSideAt = now end
                    if not started and tryStartStory(data) then
                        started = true
                        if isKaitunV2 then
                            currentActivity = "Kaitun v2 P1 · Story (DL:" .. dlCount .. "/4, Gear:" .. minPurpleGear .. "/2)"
                        else
                            currentActivity = "Kaitun P1 · Story (" .. stageLabel(math.min(65, kNorm + 1)) .. " · Lv." .. kLv .. "/15)"
                        end
                    else
                        storyFailCount += 1
                    end
                elseif kLv < 55 then
                    -- PHASE 2: Fast Level Sprint in Infinity (Lv 0/15 -> Lv 55) -> unlocks 1.4M FREE GEMS + 300K ORE + 3.5K CRESTS from codes!
                    -- Also slip in periodic Raid Boss runs (every 3m once Power >= 20K) to pick up Raid Legendary/Mythic Gear early!
                    if not started and (now - lastSideAt >= 60) and tryStartWorldBoss() then started = true; lastSideAt = now end
                    if not started and kPwr >= 20000 and (now - lastRaidAt >= 180) and tryStartRaid(data) then
                        started = true
                        lastRaidAt = now
                        currentActivity = "Kaitun · Early Raid Gear (Lv." .. kLv .. "/55)"
                    end
                    if not started then
                        safeFire("Setting", "storyAuto", false)
                        if w ~= lastObservedWave then
                            lastObservedWave = w
                            lastWaveAdvanceAt = now
                        elseif F.autoWaveStallReset ~= false and w > 10 and (now - lastWaveAdvanceAt) >= 90 then
                            local snap = math.max(20, w - 5)
                            safeFire("Setting", "opt", "waveReset", snap)
                            logBot("Kaitun P2 stall at W" .. w .. " -> reset cap W" .. snap)
                            lastWaveAdvanceAt = now
                        end
                        currentActivity = (isKaitunV2 and "Kaitun v2 · Infinity Lv." or "Kaitun P2 · Leveling Lv.") .. kLv .. "/55 (W" .. w .. ")"
                    end
                elseif not isKaitunV2 and kHard < 65 and kPwr >= 60000 and storyFailCount < 2 then
                    -- PHASE 3 (Kaitun v1): Post-Code Story Push (Normal/Hard) + WB + Boss Rush + Arena
                    if not started and (now - lastSideAt >= 45) and tryStartWorldBoss() then started = true; lastSideAt = now end
                    if not started and tryStartBossRush(data) then started = true end
                    if not started and (now - lastArenaAt >= 150) and tryStartArena() then started = true; lastArenaAt = now end
                    if not started and tryStartStory(data) then
                        started = true
                        currentActivity = "Kaitun P3 · Story Push (Lv." .. kLv .. ")"
                    else
                        storyFailCount += 1
                    end
                elseif isKaitunV2 then
                    -- PHASE 3 (Kaitun v2 — 5M Secret Rush): Lv 55+ -> PURE SPAM RAID BOSS (Gems + Gear) + WB, zero wasted side detours!
                    if not started and (now - lastSideAt >= 60) and tryStartWorldBoss() then started = true; lastSideAt = now end
                    if not started and tryStartRaid(data) then started = true; lastRaidAt = now end
                    if not started then
                        currentActivity = "Kaitun v2 · Spam Raid + 5M Summon (Lv." .. kLv .. ")"
                    end
                else
                    -- PHASE 4 (Kaitun v1): Endgame Fast Gems Farmer (World Boss -> Raid Nightmare -> Boss Rush -> Guild Boss -> Arena -> Infinity)
                    if not started and (now - lastSideAt >= 45) and tryStartWorldBoss() then started = true; lastSideAt = now end
                    if not started and (now - lastGuildBossAt >= 240) and tryStartGuildBoss(data) then started = true; lastGuildBossAt = now end
                    if not started and tryStartBossRush(data) then started = true end
                    if not started and (now - lastArenaAt >= 150) and tryStartArena() then started = true; lastArenaAt = now end
                    if not started and tryStartRaid(data) then started = true; lastRaidAt = now end
                    if not started then
                        currentActivity = "Kaitun P4 · Endgame Raid/Gems (W" .. w .. ")"
                    end
                end

            elseif primaryMode == "Raid Focus" then
                -- Continuous Raid priority (selected bosses + difficulty + party mode)
                if not started and (now - lastSideAt >= 60) and tryStartWorldBoss() then
                    started = true; lastSideAt = now
                end
                if not started and tryStartRaid(data) then
                    started = true; lastRaidAt = now
                end
                if not started and tryStartStory(data) then
                    started = true
                end

            elseif primaryMode == "Fast Gems" then
                -- Real F2P/Farmer Meta Gems engine: World Boss -> Raid (Nightmare/Auto-Safe, primary Gems/hr!) -> Boss Rush -> Guild Boss -> Arena -> Story Push -> Infinity
                if not started and (now - lastSideAt >= 45) and tryStartWorldBoss() then started = true; lastSideAt = now end
                if not started and (now - lastGuildBossAt >= 240) and tryStartGuildBoss(data) then started = true; lastGuildBossAt = now end
                if not started and tryStartBossRush(data) then started = true end
                if not started and (now - lastArenaAt >= 150) and tryStartArena() then started = true; lastArenaAt = now end
                if not started and tryStartRaid(data) then started = true; lastRaidAt = now end
                if not started and storyFailCount < 2 then
                    if tryStartStory(data) then
                        started = true
                    else
                        storyFailCount += 1
                    end
                end
                if not started then
                    local w = math.floor(tonumber(rawget(data, "wave")) or 1)
                    currentActivity = "Fast Gems · Infinity W" .. tostring(w)
                end

            elseif primaryMode == "Story Push" then
                if not started and tryStartStory(data) then started = true end

            elseif primaryMode == "Fast Level (Infinity)" or primaryMode == "Infinite Wave" or primaryMode == "Secret Hunt" then
                -- Stay locked in Infinite Wave for maximum XP/kills per minute (zero Story/Raid lobby overhead!)
                local w = math.floor(tonumber(rawget(data, "wave")) or 1)
                if w ~= lastObservedWave then
                    lastObservedWave = w
                    lastWaveAdvanceAt = now
                elseif F.autoWaveStallReset ~= false and w > 10 and (now - lastWaveAdvanceAt) >= 90 then
                    -- Stuck on tanky wave >90s -> lower waveReset temporarily to snap back to fast one-shot waves
                    local snap = math.max(20, w - 5)
                    safeFire("Setting", "opt", "waveReset", snap)
                    logBot("Wave stall detected at W" .. tostring(w) .. " (>90s) -> reset cap set to W" .. tostring(snap))
                    lastWaveAdvanceAt = now
                end
                local tag = primaryMode == "Fast Level (Infinity)" and "Fast Level · W"
                    or (primaryMode == "Secret Hunt" and "Secret Hunt · W" or "Infinite Wave · W")
                currentActivity = tag .. tostring(w)

            elseif primaryMode == "Events & Rush" then
                if not started and (now - lastSideAt >= 45) and tryStartWorldBoss() then started = true; lastSideAt = now end
                if not started and (now - lastGuildBossAt >= 240) and tryStartGuildBoss(data) then started = true; lastGuildBossAt = now end
                if not started and tryStartBossRush(data) then started = true end
                if not started and (now - lastSideAt >= 35) and tryStartElemRush(data) then started = true; lastSideAt = now end
                if not started and (now - lastArenaAt >= 150) and tryStartArena() then started = true; lastArenaAt = now end
                if not started and (now - lastRaidAt >= 45) and tryStartRaid(data) then started = true; lastRaidAt = now end
                if not started and tryStartStory(data) then started = true end

            else
                -- Auto Balanced (default smart rotation)
                local raidInt = math.max(15, tonumber(T.raidIntervalSec) or 60)
                if not started and (now - lastSideAt >= 45) and tryStartWorldBoss() then started = true; lastSideAt = now end
                if not started and (now - lastGuildBossAt >= 300) and tryStartGuildBoss(data) then started = true; lastGuildBossAt = now end
                if not started and tryStartBossRush(data) then started = true end
                if not started and (now - lastSideAt >= 40) and tryStartElemRush(data) then started = true; lastSideAt = now end
                if not started and (now - lastArenaAt >= 180) and tryStartArena() then started = true; lastArenaAt = now end
                if not started and (now - lastRaidAt >= raidInt) and tryStartRaid(data) then started = true; lastRaidAt = now end
                if not started and tryStartStory(data) then started = true end
            end

            if started then lastBattleStartAt = now end
        elseif idleFor < 15 then
            if currentActivity:sub(1, 7) == "Booting" or currentActivity:sub(1, 8) == "Starting" or currentActivity == "Equip Best Team" then
                local w = math.floor(tonumber(rawget(data, "wave")) or 1)
                currentActivity = "Fighting Wave " .. tostring(w)
            end
        end
    end

    task.wait(DELAY)
end
