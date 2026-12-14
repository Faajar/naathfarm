-- ============================================================================
-- NaathFarm — Anime Pixel Legends Full Auto-Farm v2.0 (Pure-Remote Ultra-Low RAM)
-- Supports ALL 28 Game Settings toggles, 8 Options, and 4 Tuning knobs!
-- Runs cleanly with ROVE_NO_GAME_SCRIPTS=1 (~45-50 MB RAM, ~0% CPU steady-state).
-- ============================================================================
local Players = game:GetService("Players")
local RS = game:GetService("ReplicatedStorage")
local lp = Players.LocalPlayer

local SETTINGS = NAATH_SETTINGS or { features = {}, options = {}, tuning = {} }
local F = SETTINGS.features or {}
local O = SETTINGS.options or {}
local T = SETTINGS.tuning or {}
local DELAY = math.max(1.2, tonumber(T.actionDelaySec) or 1.8)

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
-- OFFICIAL GAME TABLES (Extracted directly from RS.Shared — works with 0 LocalScripts)
-- ============================================================================
local HERO_RARITY = {}
local function _regList(rar, csv)
    for id in string.gmatch(csv, "[^,]+") do HERO_RARITY[id] = rar end
end
_regList("Rare", "bamboo,blossom,boar,brawler,butterfly,checker,cook,hunter,marksman,namek,rctdoc,sand,scarlet,slinger,sunblade,thunder,tide,twilight")
_regList("Epic", "archer,assassin,captain,cherry,clay,cleaver,crow,diamond,firefist,flamepillar,frost,gemmaster,masked,paladin,prince,reaper,reindeer,rocket,sealer,skydragon,slayer,sniper,spirit,surgeon,swords3,titan")
_regList("Legendary", "archdevil,avenger,bald,braid,chise,curse,dragonsaint,flame,fox,goddess,golden,gunner,light,limitless,redhair,rejector,rubber,scientist,shieldhero,spiky,tyrant,valkyrie,warlord,watergod,witch,wolf")
_regList("Mythic", "antimagic,ashknight,despair,elias,firefoot,flamemask,hawk,herohunter,knight,lioness,overseer,pride,sorcerer,soulking,swordsman,tempest,windspirit")
_regList("Secret", "herox,moonfang,finalmoonfang,shadow")

local RARITY_RANK = { Common = 1, Uncommon = 2, Rare = 3, Epic = 4, Legendary = 5, Mythic = 6, Secret = 7, Divine = 8 }
local RARITY_BY_NUM = { [1] = "Common", [2] = "Uncommon", [3] = "Rare", [4] = "Epic", [5] = "Legendary", [6] = "Mythic", [7] = "Secret", [8] = "Divine" }
local GEAR_RAR_NUM = { Common = 1, Uncommon = 2, Rare = 2, Epic = 3, Legendary = 4, Mythic = 5 }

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
    ["golden sky emperor"] = "sb_gold", ["gold"] = "sb_gold", ["sb_gold"] = "sb_gold",
}

local ELEM_BOSSES = { "er_puck", "er_guanyin", "er_ifrit", "er_adam", "er_statue" }

-- Ordered highest-tier -> lowest-tier for Ramen auto-cooking
local RAMEN_RECIPES = {
    { id = "parfait",   need = { starmilk = 4, galaxyberry = 3, starsugar = 3 } },
    { id = "dragonbun", need = { emberspice = 2, dough = 4, dragonmeat = 3 } },
    { id = "shavedice", need = { blueberrysyrup = 3, starfruit = 2, icecrystal = 4 } },
    { id = "firecurry", need = { rice = 3, flamepepper = 3, curryspice = 3, vegbundle = 2 } },
    { id = "sushi",     need = { rice = 3, salmon = 3, tuna = 3, nori = 2, roe = 2 } },
    { id = "meatbone",  need = { garlic = 2, rawmeat = 2, soyglaze = 2 } },
    { id = "ramen",     need = { scallion = 2, pork = 2, noodle = 3 } },
    { id = "taiyaki",   need = { wheat = 3, egg = 1, redbean = 2 } },
    { id = "dango",     need = { blossom = 1, matcha = 1, riceflour = 3 } },
    { id = "onigiri",   need = { nori = 1, plum = 1, rice = 2 } },
}

-- ============================================================================
-- FULL BINARY REPLICATOR DECODER v2.0 (Fixes 0x10 empty table -> 100% full decode!)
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
        -- Empty table {}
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
            if k ~= nil then
                map[k] = v
            end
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
            -- Full snapshot packet: { "\0", "\239\191\175", "PlayerData", <PlayerDataTable> }
            if op[3] == "PlayerData" and type(op[4]) == "table" then
                for k, v in pairs(op[4]) do
                    directData[k] = v
                end
                directData._synced = true
                updated = true
            -- Incremental delta packet: { opType, pathTblOrStr, val }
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
        if val == val and val >= 0 and val < 1e15 then
            return val
        end
    end
    return nil
end

local function decodeReplicatorBuffer(buf)
    local blen = buffer.len(buf)
    if blen < 8 then return false end
    local root, _ = decodeValue(buf, 0, blen, 0)
    if applyPatchOps(root) then
        return true
    end
    -- Fallback for compact delta frames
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
                            logBot("Full PlayerData v2.0 Synced! gems=" .. tostring(directData.gems) .. " heroes=" .. hCnt .. " bestW=" .. tostring(directData.best))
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
    idx = math.max(1, idx)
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

-- Battle & Secret Boss event listeners
local joinedAt = os.clock()
local lastBattleEventAt = 0
local battleCount = 0
local currentActivity = "Starting v2.0"

local battleRE = Remotes and Remotes:FindFirstChild("Battle")
if battleRE and battleRE.OnClientEvent then
    battleRE.OnClientEvent:Connect(function(payload)
        lastBattleEventAt = os.clock()
        battleCount += 1
        -- Handle Boss Rush interactive continue prompt when autoBossRush is on
        if type(payload) == "table" then
            if F.autoBossRush and (payload.op == "rushchoice" or payload.rushchoice) then
                task.spawn(function()
                    task.wait(0.6)
                    safeInvoke("Rush", "continue")
                end)
            end
            if payload.op == "offer" or payload.offer then
                task.spawn(function()
                    task.wait(0.4)
                    if F.fightSecretBoss then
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

    local pwr = math.floor(tonumber((lp and lp:GetAttribute("Power")) or rawget(data, "power") or 0) or 0)
    local lvl = math.floor(tonumber(rawget(data, "level") or (lp and lp:GetAttribute("Level")) or 1) or 1)
    local wave = math.floor(tonumber(rawget(data, "wave")) or 1)
    local bestWave = math.max(wave, math.floor(tonumber(rawget(data, "best")) or wave))
    local kills = math.floor(tonumber(rawget(data, "totalKills")) or 0)

    -- Heroes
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

    -- Gear (from data.gear map: g143 = { t="eq_...", r=5, l=... })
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

    -- Pets (from data.petBag map: p131 = { k="pet_toad", s=..., sh=... })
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

    -- Currencies & Resources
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
-- FEATURE MODULES (ALL 28 TOGGLES)
-- ============================================================================
local function scoreHero(data, hid, entry)
    local rar = getHeroRarity(hid, entry)
    local rScore = (RARITY_RANK[rar] or 3) * 10000
    local lvTbl = rawget(data, "lv")
    local evoTbl = rawget(data, "evo")
    local hLv = (type(lvTbl) == "table" and tonumber(lvTbl[hid])) or 1
    local isEvo = (type(evoTbl) == "table" and evoTbl[hid] == true) and 1 or 0
    local dupes = (type(rawget(data, "dupes")) == "table" and tonumber(data.dupes[hid])) or 0
    return rScore + isEvo * 6000 + hLv * 80 + math.min(dupes, 50) * 15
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

local lastTeamSig = ""
local function syncBestTeam(data)
    if not F.autoBestTeam or not data then return end
    local owned = rawget(data, "owned")
    if type(owned) ~= "table" or countTable(owned) == 0 then return end
    local ranked = {}
    for hid, entry in pairs(owned) do
        table.insert(ranked, { id = hid, score = scoreHero(data, hid, entry) })
    end
    table.sort(ranked, function(a, b) return a.score > b.score end)
    local best4 = {}
    for i = 1, math.min(4, #ranked) do table.insert(best4, ranked[i].id) end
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
        logBot("SetTeam: " .. table.concat(best4, ","))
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
        for _, hid in ipairs(team) do
            local curLv = tonumber(lvTbl[hid]) or 1
            if curLv < 100 then
                if (tonumber(dupesTbl[hid]) or 0) > 0 then
                    local ok, res = safeInvoke("Level", "dupe", hid)
                    if ok and type(res) == "table" and res.ok == true then
                        logBot("Level(dupe," .. hid .. ") -> Lv." .. tostring(res.lv or "?"))
                        task.wait(0.35)
                    end
                end
                for _, stier in ipairs({ "l", "m", "s" }) do
                    if (tonumber(scrollsTbl[stier]) or 0) > 0 then
                        local ok, res = safeInvoke("Level", "scroll", hid, stier)
                        if ok and type(res) == "table" and res.ok == true then
                            logBot("Level(scroll," .. hid .. "," .. stier .. ")")
                            task.wait(0.35)
                            break
                        end
                    end
                end
            end
        end
    end

    if F.autoAwaken then
        for _, hid in ipairs(team) do
            if not evoTbl[hid] then
                if F.useSecretDivine or not isSecretOrDivineHero(hid) then
                    local ok, res = safeInvoke("Evolve", hid)
                    if ok and type(res) == "table" and res.ok == true then
                        logBot("Awaken(" .. hid .. ") OK!")
                        task.wait(0.5)
                    end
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
    return r * 10000 + l * 100 + statSum * 10
end

local function doGearAndSalvage(data)
    local gearTbl = rawget(data, "gear")
    if type(gearTbl) ~= "table" then return end
    local equipTbl = rawget(data, "equip") or {}
    local wornSet = {}
    for _, slots in pairs(equipTbl) do
        if type(slots) == "table" then
            for _, gid in pairs(slots) do
                if type(gid) == "string" then wornSet[gid] = true end
            end
        end
    end

    if F.autoGear then
        local team = getTeamArray(data)
        local ranked = {}
        for gid, gv in pairs(gearTbl) do
            if type(gv) == "table" and not wornSet[gid] then
                table.insert(ranked, { id = gid, score = scoreGear(gv) })
            end
        end
        table.sort(ranked, function(a, b) return a.score > b.score end)
        local rIdx = 1
        for _, hid in ipairs(team) do
            local slots = type(equipTbl[hid]) == "table" and equipTbl[hid] or {}
            local curCount = countTable(slots)
            if curCount < 4 and rIdx <= #ranked then
                local bestGid = ranked[rIdx].id
                rIdx += 1
                local ok, res = safeInvoke("Gear", "equip", hid, bestGid)
                if ok and type(res) == "table" and res.ok == true then
                    wornSet[bestGid] = true
                    logBot("Gear equip " .. bestGid .. " -> " .. hid)
                    task.wait(0.35)
                end
            end
        end
    end

    if F.autoSalvage then
        local maxRarName = tostring(O.salvageUpTo or "Epic")
        local maxRar = GEAR_RAR_NUM[maxRarName] or 3
        local toSalvage = 0
        for gid, gv in pairs(gearTbl) do
            if type(gv) == "table" and not wornSet[gid] and not gv.lk then
                local r = tonumber(gv.r) or 1
                if r <= maxRar then toSalvage += 1 end
            end
        end
        if toSalvage >= 5 then
            local ok, res = safeInvoke("Gear", "salvageall", maxRar)
            if ok and type(res) == "table" and res.ok == true then
                logBot("Gear salvageall(<=" .. maxRarName .. ") -> " .. serializeShort(res))
            end
        end
    end
end

local function doCrest(data)
    if not F.autoCrest then return end
    local tokens = tonumber(rawget(data, "crestTokens")) or 0
    if tokens < 10 then return end
    local team = getTeamArray(data)
    local crestsTbl = rawget(data, "crests") or {}
    for _, hid in ipairs(team) do
        local curCrest = crestsTbl[hid]
        local curTier = curCrest and (CREST_TIER[curCrest] or 2) or 0
        if curTier < 5 then
            local ok, res = safeInvoke("Crest", "roll", hid)
            if ok and type(res) == "table" and res.ok == true then
                local newId = res.id or res.crest
                local newTier = newId and (CREST_TIER[newId] or 2) or 0
                if newTier > curTier then
                    safeInvoke("Crest", "replace")
                    logBot("Crest(" .. hid .. ") equipped " .. tostring(newId))
                else
                    safeInvoke("Crest", "keep")
                end
                task.wait(0.4)
                break
            end
        end
    end
end

local function doPets(data)
    if F.autoHatchEggs then
        local pEggs = tonumber(rawget(data, "petEggs")) or 0
        local bEggs = tonumber(rawget(data, "beastEggs")) or 0
        if pEggs > 0 then
            local batch = pEggs >= 10 and 10 or 1
            local ok, res = safeInvoke("Pet", "hatch", "egg", batch)
            if not (ok and type(res) == "table" and res.ok == true) then
                ok, res = safeInvoke("Pet", "hatch", batch)
            end
            if ok and type(res) == "table" and res.ok == true then
                logBot("Pet hatch x" .. batch .. " OK")
                task.wait(0.5)
            end
        elseif bEggs > 0 then
            local ok, res = safeInvoke("Pet", "hatch", "beast", 1)
            if ok and type(res) == "table" and res.ok == true then
                logBot("Beast Egg hatched!")
                task.wait(0.5)
            end
        end
    end

    local pBag = rawget(data, "petBag")
    if type(pBag) ~= "table" then return end
    local curPetId = rawget(data, "petId")

    if F.autoPets then
        local pref = tostring(O.equipPet or "Best")
        if pref == "None" then
            if curPetId and #tostring(curPetId) > 0 then
                safeInvoke("Pet", "unequip")
            end
        else
            local bestId, bestScore = nil, -1
            for pid, pv in pairs(pBag) do
                if type(pv) == "table" and type(pv.k) == "string" then
                    local r = PET_RARITY_NUM[pv.k] or 1
                    if not (pref == "No Divine" and r >= 6) then
                        local sc = r * 1000 + (tonumber(pv.sh) or 0) * 150 + (tonumber(pv.st) or 0) * 80
                        if sc > bestScore then
                            bestScore = sc
                            bestId = pid
                        end
                    end
                end
            end
            if bestId and bestId ~= curPetId then
                local ok, res = safeInvoke("Pet", "equip", bestId)
                if ok and type(res) == "table" and res.ok == true then
                    logBot("Pet equip -> " .. bestId)
                    curPetId = bestId
                    task.wait(0.4)
                end
            end
        end
    end

    if F.autoSellCommonPets then
        local sellIds = {}
        for pid, pv in pairs(pBag) do
            if pid ~= curPetId and type(pv) == "table" and type(pv.k) == "string" and not pv.lk then
                if (PET_RARITY_NUM[pv.k] or 1) == 1 and (tonumber(pv.sh) or 0) == 0 then
                    table.insert(sellIds, pid)
                    if #sellIds >= 40 then break end
                end
            end
        end
        if #sellIds >= 5 then
            local ok, res = safeInvoke("Pet", "sellmany", sellIds)
            if ok and type(res) == "table" and res.ok == true then
                logBot("Sold " .. #sellIds .. " common pets!")
            end
        end
    end
end

local function doClaimsAndDaily(data)
    if F.autoDaily then
        local daily = rawget(data, "daily")
        if type(daily) == "table" and daily.claimed == false then
            local ok, res = safeInvoke("Claim", "daily")
            if ok and type(res) == "table" and res.ok == true then
                logBot("Claim(daily) -> " .. serializeShort(res))
            end
        end
    end
    if F.autoClaim or F.autoMissions then
        local ok, res = safeInvoke("Claim", "all")
        if ok and type(res) == "table" and res.ok == true then
            logBot("Claim(all) -> " .. serializeShort(res))
        end
        local q = rawget(data, "quest")
        if type(q) == "table" and q.bonus == false then
            safeInvoke("Claim", "bonus")
        end
        local off = rawget(data, "offline")
        if type(off) == "table" and (tonumber(off.secs) or 0) >= 60 then
            local ook, ores = safeInvoke("Claim", "offline")
            if ook and type(ores) == "table" and ores.ok == true then
                logBot("Claim(offline) -> " .. serializeShort(ores))
            end
        end
    end
end

local function doRamen(data)
    if not F.autoRamen then return end
    local ingr = rawget(data, "ingr")
    if type(ingr) == "table" then
        for _, rec in ipairs(RAMEN_RECIPES) do
            local canCook = true
            for ik, reqAmt in pairs(rec.need) do
                if (tonumber(ingr[ik]) or 0) < reqAmt then
                    canCook = false
                    break
                end
            end
            if canCook then
                local ok, res = safeInvoke("Ramen", "cook", rec.id)
                if ok and type(res) == "table" and res.ok == true then
                    logBot("Ramen cook(" .. rec.id .. ") OK!")
                    task.wait(0.4)
                    safeInvoke("Ramen", "eat", rec.id)
                end
                break
            end
        end
    end
    -- Also eat any cooked food already in bag
    local foods = rawget(data, "foods")
    if type(foods) == "table" then
        for _, rec in ipairs(RAMEN_RECIPES) do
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
    -- Collect completed runs
    local runs = tav.run
    if type(runs) == "table" then
        for slotKey, r in pairs(runs) do
            if type(r) == "table" then
                local endAt = tonumber(r.at) or tonumber(r.endAt) or 0
                if endAt > 0 and os.time() >= endAt then
                    local ok, res = safeInvoke("Tavern", "collect", slotKey)
                    if ok and type(res) == "table" and res.ok == true then
                        logBot("Tavern collect(" .. tostring(slotKey) .. ") OK!")
                        task.wait(0.4)
                    end
                end
            end
        end
    end
    -- Pick non-team heroes to send on open quests (1..3)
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
            for idx = 1, 4 do
                if not targetIdx or idx == targetIdx then
                    local party = { bench[1], bench[2] }
                    local ok, res = safeInvoke("Tavern", "send", idx, party)
                    if ok and type(res) == "table" and res.ok == true then
                        logBot("Tavern send(slot " .. idx .. ") OK!")
                        break
                    end
                end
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
    -- If current focus is already on team and not maxed, keep it; else pick team hero with lowest bond XP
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
            if ok and type(res) == "table" and res.ok == true then
                logBot("Bond focus -> " .. bestHero)
            end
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
end

-- Parse configured Raid Boss priority list into official IDs
local function getRaidPriorityIds()
    local raw = tostring(O.raidBosses or "Gun Devil, Twin Devils, Siege Golem")
    local out, seen = {}, {}
    for part in string.gmatch(raw, "[^,]+") do
        local key = part:lower():gsub("^%s+", ""):gsub("%s+$", "")
        local bid = RAID_NAME_MAP[key]
        if bid and not seen[bid] then
            seen[bid] = true
            table.insert(out, bid)
        end
    end
    if #out == 0 then out = { "raid_gun", "rb_twin", "rb_golem" } end
    return out
end

-- ============================================================================
-- STARTUP HANDSHAKE & SERVER-SIDE AUTO FLAGS
-- ============================================================================
report("Booting APL v2.0...", "Full Auto-Farm", "Syncing Data")
task.wait(4)

local data = getData()
pushStats(data)
logBot("v2.0 active | mode=" .. tostring(O.mode or "Farm") .. " | gems=" .. tostring(data and rawget(data, "gems")) .. " | heroes=" .. tostring(countTable(data and rawget(data, "owned"))))

-- Sync built-in server settings immediately
if F.auto2xSpeed then safeFire("Setting", "speed", 2) end
if F.keepAutoUltsOn then safeFire("Setting", "auto", true) end
if F.autoStory then safeFire("Setting", "storyAuto", true) end
if F.autoRaid then safeFire("Setting", "raidAuto", true) end
if F.autoBossRush then safeFire("Setting", "opt", "rushAuto", true) end
if F.fightSecretBoss or O.mode == "Secret Hunt" then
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

if data then syncBestTeam(data) end

-- Redeem Promo Codes once on startup
local rawCodes = tostring(O.redeemCodes or "")
if #rawCodes > 0 then
    for code in string.gmatch(rawCodes, "[^,%s]+") do
        local _, res = safeInvoke("Code", code)
        logBot("Code(" .. code .. ") -> " .. serializeShort(res))
        task.wait(0.6)
    end
end

-- ============================================================================
-- MAIN FARM LOOP (Coordinated Maintenance + Priority Battle Scheduler)
-- ============================================================================
local lastClaimAt = 0
local lastMaintAt = 0
local lastSideAt = 0
local lastBattleStartAt = 0
local lastGuildBossAt = 0
local lastArenaAt = 0
local lastRaidAt = 0
local raidCursor = 1
local elemCursor = 1
local spentGems = 0

while true do
    if not data then data = getData() end
    local now = os.clock()

    if data then
        local isSecretHunt = (tostring(O.mode or "Farm") == "Secret Hunt")

        -- 1) AUTO SUMMON (Free daily pull + Gems pull respecting Keep/Power/Budget)
        if F.autoSummon then
            local daily = rawget(data, "daily")
            if type(daily) == "table" and tonumber(daily.freeAt) and os.time() >= tonumber(daily.freeAt) then
                local ok, res = safeInvoke("Roll", "free")
                if ok and type(res) == "table" and res.ok == true then
                    logBot("Free Summon claimed!")
                    task.wait(1)
                    syncBestTeam(data)
                end
            end
            local gems = tonumber(rawget(data, "gems")) or 0
            local keep = tonumber(T.gemsToKeep) or 0
            local targetPwr = tonumber(T.summonUntilPower) or 0
            local budget = tonumber(T.summonBudget) or 0
            local curPwr = tonumber(lp and lp:GetAttribute("Power")) or 0
            local pullSize = (O.summonSize == "x50") and 50 or 10
            local minCost = (pullSize == 50) and 5000 or 1000
            if gems - keep >= minCost and (targetPwr <= 0 or curPwr < targetPwr) and (budget <= 0 or spentGems < budget) then
                currentActivity = "Auto Summon x" .. pullSize
                local ok, res = safeInvoke("Roll", pullSize)
                logBot("Roll(" .. pullSize .. ") -> " .. serializeShort(res))
                if ok and type(res) == "table" and res.ok ~= false then
                    spentGems += minCost
                    task.wait(1.2)
                    syncBestTeam(data)
                end
            end
        end

        -- 2) CLAIMS & DAILY (every 60s)
        if now - lastClaimAt >= 60 then
            lastClaimAt = now
            doClaimsAndDaily(data)
            if F.autoWorldBoss and (tonumber(rawget(data, "wbBags")) or 0) > 0 then
                safeInvoke("WorldBoss", "openbag")
            end
            doGuildMaintenance(data)
        end

        -- 3) UPGRADES & SIDE MAINTENANCE (every 90s — non-blocking!)
        if now - lastMaintAt >= 90 then
            lastMaintAt = now
            syncBestTeam(data)
            doLevelAndAwaken(data)
            doGearAndSalvage(data)
            doCrest(data)
            doPets(data)
            doRamen(data)
            doTavern(data)
            doBondFocus(data)
        end

        -- 4) PRIORITY BATTLE SCHEDULER (only triggers when idle >= 15s so active fights never interrupt!)
        local idleFor = now - lastBattleEventAt
        local canStartBattle = (now - joinedAt >= 12) and (idleFor >= 15) and (now - lastBattleStartAt >= 20)

        if canStartBattle then
            local started = false

            -- 4a. World Boss (highest priority when alive)
            if not started and not isSecretHunt and F.autoWorldBoss and (now - lastSideAt >= 45) then
                local ok, wbv = safeInvoke("WorldBoss", "view")
                if ok and type(wbv) == "table" and wbv.alive == true and not wbv.dead then
                    local fok, fres = safeInvoke("WorldBoss", "fight")
                    if fok and type(fres) == "table" and fres.ok == true then
                        started = true
                        lastBattleStartAt = now
                        lastSideAt = now
                        currentActivity = "Fighting World Boss"
                        logBot("Entered World Boss!")
                    end
                end
            end

            -- 4b. Guild Boss (every 5 min if in guild)
            if not started and not isSecretHunt and F.autoGuild and #(tostring(rawget(data, "guild") or "")) > 0 and (now - lastGuildBossAt >= 300) then
                lastGuildBossAt = now
                local fok, fres = safeInvoke("Guild", "bossstart")
                if fok and type(fres) == "table" and fres.ok == true then
                    started = true
                    lastBattleStartAt = now
                    currentActivity = "Fighting Guild Boss"
                    logBot("Started Guild Boss!")
                end
            end

            -- 4c. Boss Rush (when off 1h cooldown)
            if not started and not isSecretHunt and F.autoBossRush then
                local clearAt = tonumber(rawget(data, "rushClearAt")) or 0
                if os.time() >= clearAt + 3600 then
                    local ok, res = safeInvoke("Rush", "start", "bijuu")
                    if ok and type(res) == "table" and res.ok == true then
                        started = true
                        lastBattleStartAt = now
                        currentActivity = "Boss Rush (Bijuu)"
                        logBot("Started Boss Rush!")
                    end
                end
            end

            -- 4d. Elemental Rush (when Elem Keys > 0)
            if not started and not isSecretHunt and F.autoElementalRush and (tonumber(rawget(data, "elemKeys")) or 0) > 0 and (now - lastSideAt >= 40) then
                local eBoss = ELEM_BOSSES[elemCursor] or "er_puck"
                elemCursor = (elemCursor % #ELEM_BOSSES) + 1
                local ok, res = safeInvoke("Elem", "start", eBoss)
                if ok and type(res) == "table" and res.ok == true then
                    started = true
                    lastBattleStartAt = now
                    lastSideAt = now
                    currentActivity = "Elemental Rush (" .. prettyName(eBoss) .. ")"
                    logBot("Started Elemental Rush: " .. eBoss)
                end
            end

            -- 4e. Arena (every 3 min)
            if not started and not isSecretHunt and F.autoArena and (now - lastArenaAt >= 180) then
                lastArenaAt = now
                local ok, aRes = safeInvoke("Arena", "list")
                if ok and type(aRes) == "table" and type(aRes.list) == "table" and #aRes.list > 0 then
                    -- Pick lowest power opponent
                    local tgt = aRes.list[1]
                    for _, op in ipairs(aRes.list) do
                        if (tonumber(op.power) or 9e15) < (tonumber(tgt.power) or 9e15) then tgt = op end
                    end
                    if tgt and tgt.userId then
                        local fok, fres = safeInvoke("Arena", "fight", tgt.userId)
                        if fok and type(fres) == "table" and fres.ok == true then
                            started = true
                            lastBattleStartAt = now
                            currentActivity = "Arena Match"
                            logBot("Started Arena vs " .. tostring(tgt.userId))
                        end
                    end
                end
            end

            -- 4f. Auto Raid (configured priority list, solo lobby -> start)
            if not started and not isSecretHunt and F.autoRaid and (now - lastRaidAt >= 90) then
                local bosses = getRaidPriorityIds()
                local bid = bosses[raidCursor] or bosses[1]
                raidCursor = (raidCursor % #bosses) + 1
                lastRaidAt = now
                local cok, cres = safeInvoke("Raid", "create", bid, 1)
                if cok and type(cres) == "table" and cres.ok == true then
                    task.wait(0.4)
                    local sok, sres = safeInvoke("Raid", "start")
                    if sok and type(sres) == "table" and sres.ok == true then
                        started = true
                        lastBattleStartAt = now
                        currentActivity = "Raid: " .. prettyName(bid)
                        logBot("Started Raid(" .. bid .. ")")
                    end
                end
            end

            -- 4g. Auto Story / Hard / Nightmare / Abyss (primary infinite farm loop!)
            if not started and F.autoStory then
                local cN = getHighestCleared(rawget(data, "story"))
                local diff, nextStage = "normal", math.min(65, cN + 1)
                if F.autoHardNightmare and cN >= 65 then
                    local cH = getHighestCleared(rawget(data, "storyHard"))
                    if cH < 65 then
                        diff, nextStage = "hard", cH + 1
                    else
                        local cNi = getHighestCleared(rawget(data, "storyNight"))
                        if cNi < 65 then
                            diff, nextStage = "night", cNi + 1
                        else
                            local cAb = getHighestCleared(rawget(data, "storyAbyss"))
                            diff, nextStage = "abyss", math.min(65, cAb + 1)
                        end
                    end
                end
                lastBattleStartAt = now
                currentActivity = "Story " .. diff:gsub("^%l", string.upper) .. " " .. stageLabel(nextStage)
                local ok, res = safeInvoke("Story", "start", nextStage, diff)
                logBot("Story(" .. nextStage .. "," .. diff .. ") -> " .. serializeShort(res))
            end
        elseif idleFor < 15 then
            if currentActivity:sub(1, 7) == "Booting" or currentActivity:sub(1, 8) == "Starting" or currentActivity == "Equip Best Team" then
                local w = math.floor(tonumber(rawget(data, "wave")) or 1)
                currentActivity = "Fighting Wave " .. tostring(w)
            end
        end
    end

    task.wait(DELAY)
end
