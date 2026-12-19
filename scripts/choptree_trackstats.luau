-- Chop a Tree and Grow an Egg — Live TrackStats + Hot-Reload Auto-Actions
-- Telemetry read-only (Playtime Coins P, Cash, Force, Chocolate, Income/s, PenEggs/PenPets/Mounts, Backpack Tools)
-- + Auto-Action Engine (Auto-Daily, Auto-FreeGift, Auto-Offline, Auto-Quests, Auto-EquipBest, Auto-Chop, Auto-Shop, Custom Codes).
-- Semua fitur Auto-Action default OFF dan dikendalikan live lewat Game Settings (_G.NAATH_SETTINGS) tanpa perlu restart tab.

if type(_G.__NAATH_TEARDOWN) == "function" then
    pcall(_G.__NAATH_TEARDOWN)
end

local running = true
_G.__NAATH_TEARDOWN = function()
    running = false
end

local Players = game:GetService("Players")
local RS = game:GetService("ReplicatedStorage")
local CollectionService = game:GetService("CollectionService")
local HttpService = game:GetService("HttpService")
local lp = Players.LocalPlayer

local function readSettings()
    local root = (type(_G.NAATH_SETTINGS) == "table" and _G.NAATH_SETTINGS) or {}
    local feats = (type(root.features) == "table" and root.features) or {}
    local opts = (type(root.options) == "table" and root.options) or {}
    local tune = (type(root.tuning) == "table" and root.tuning) or {}

    local function boolOpt(tbl, key, defVal)
        if tbl[key] == nil then
            return defVal
        end
        return tbl[key] == true
    end

    local function numOpt(tbl, key, defVal, minV, maxV)
        local n = tonumber(tbl[key])
        if not n then
            return defVal
        end
        if minV and n < minV then
            n = minV
        end
        if maxV and n > maxV then
            n = maxV
        end
        return math.floor(n)
    end

    return {
        -- Telemetry
        trackTimePoints = boolOpt(feats, "ctTrackTimePoints", true),
        trackCashAndForce = boolOpt(feats, "ctTrackCashAndForce", true),
        trackEggsAndPets = boolOpt(feats, "ctTrackEggsAndPets", true),
        trackBackpackTools = boolOpt(feats, "ctTrackBackpackTools", true),
        stallAlert = boolOpt(feats, "ctStallAlert", true),
        primaryMetric = tostring(opts.ctPrimaryMetric or "Coins / Cash"),
        targetTimePoints = numOpt(tune, "ctTargetTimePoints", 500, 0, 1000000),
        reportIntervalSec = numOpt(tune, "ctReportIntervalSec", 10, 5, 60),
        stallAlertMin = numOpt(tune, "ctStallAlertMin", 3, 2, 30),
        -- Auto-Actions (ALL default false = pure read-only AFK unless explicitly enabled)
        autoDaily = boolOpt(feats, "ctAutoDaily", false),
        autoFreeGift = boolOpt(feats, "ctAutoFreeGift", false),
        autoOfflineClaim = boolOpt(feats, "ctAutoOfflineClaim", false),
        autoClaimQuests = boolOpt(feats, "ctAutoClaimQuests", false),
        autoEquipBestPets = boolOpt(feats, "ctAutoEquipBestPets", false),
        autoTutorial = boolOpt(feats, "ctAutoTutorial", false),
        autoChop = boolOpt(feats, "ctAutoChop", false),
        autoCollectMutated = boolOpt(feats, "ctAutoCollectMutated", false),
        autoCollectBestFruit = boolOpt(feats, "ctAutoCollectBestFruit", false),
        autoCollectFruits = boolOpt(feats, "ctAutoCollectFruits", false),
        includeGiantAsMutated = boolOpt(feats, "ctIncludeGiantAsMutated", true),
        keepMutatedFruits = boolOpt(feats, "ctKeepMutatedFruits", true),
        autoFeedIncubator = boolOpt(feats, "ctAutoFeedIncubator", false),
        autoHatchEggs = boolOpt(feats, "ctAutoHatchEggs", false),
        autoTrain = boolOpt(feats, "ctAutoTrain", false),
        autoBuyAxe = boolOpt(feats, "ctAutoBuyAxe", false),
        autoBuyMounts = boolOpt(feats, "ctAutoBuyMounts", false),
        autoUpgradeGarden = boolOpt(feats, "ctAutoUpgradeGarden", false),
        autoUpgradeTrain = boolOpt(feats, "ctAutoUpgradeTrain", false),
        fruitPriority = tostring(opts.ctFruitPriority or "Mutated First -> Best Fruit"),
        mutatedFruitFilter = tostring(opts.ctMutatedFruitFilter or ""),
        redeemCodes = tostring(opts.ctRedeemCodes or ""),
        timePointsReserve = numOpt(tune, "ctTimePointsReserve", 0, 0, 1000000),
        cashReserve = numOpt(tune, "ctCashReserve", 0, 0, 1000000000000),
        actionIntervalSec = numOpt(tune, "ctActionIntervalSec", 30, 5, 300),
        fruitMaxWalkDist = numOpt(tune, "ctFruitMaxWalkDist", 250, 30, 800),
        walkSpeed = numOpt(tune, "ctWalkSpeed", 0, 0, 120),
    }
end

local function isTimeOrNoiseText(raw)
    local s = tostring(raw or "")
    local low = string.lower(s)
    -- Tolak clock/timer (05:42), progress ratio (10/60), delta (+50), persen (50%), multiplier (2x)
    if string.find(s, ":", 1, true) or string.find(s, "/", 1, true) or string.find(s, "%", 1, true) then
        return true
    end
    if string.match(s, "^%s*[+%-]") then
        return true
    end
    if string.match(low, "%d%s*[x×]%s*$") or string.match(low, "^%s*[x×]%s*%d") then
        return true
    end
    -- Tolak format durasi waktu agar "5m 30s" atau "12m" TIDAK dianggap 5,000,000 / 12,000,000
    if string.match(low, "%d%s*h%s*%d")
        or string.match(low, "%d%s*m%s*%d+%s*s")
        or string.match(low, "%d%s*d%s*%d")
        or string.match(low, "%d%s*s%s*$")
        or string.find(low, "min", 1, true)
        or string.find(low, "sec", 1, true)
        or string.find(low, "hour", 1, true)
        or string.find(low, "hr", 1, true)
        or string.find(low, "left", 1, true)
        or string.find(low, "next", 1, true)
        or string.find(low, "claim", 1, true)
        or string.find(low, "reward", 1, true)
        or string.find(low, "price", 1, true)
        or string.find(low, "cost", 1, true)
        or string.find(low, "buy", 1, true)
        or string.find(low, "free", 1, true) then
        return true
    end
    -- Tolak lowercase "1m", "5m" (menit); angka Juta di game selalu "1.5M" / "1M" (huruf besar M) atau angka biasa
    if string.match(s, "%d%s*m%s*$") then
        return true
    end
    return false
end

local function parseNum(val)
    if type(val) == "number" then
        if val ~= val or val == math.huge or val == -math.huge then
            return nil
        end
        return math.floor(val)
    end
    local raw = tostring(val or "")
    if #raw == 0 or isTimeOrNoiseText(raw) then
        return nil
    end
    local cleaned = raw:gsub(",", ""):gsub("%$", ""):gsub("^%s+", ""):gsub("%s+$", "")
    local numStr, suf, tail = string.match(cleaned, "^[^%d%-]*(%d+%.?%d*)%s*([kKmMbBtTqQ]?)(.*)$")
    local n = tonumber(numStr)
    if not n then
        return nil
    end
    local tailTrim = (tail or ""):gsub("^%s+", ""):gsub("%s+$", "")
    if #tailTrim > 0 then
        local tl = string.lower(tailTrim)
        if tl ~= "p" and tl ~= "pt" and tl ~= "pts" and tl ~= "coin" and tl ~= "coins" and tl ~= "cash" then
            return nil
        end
    end
    suf = string.lower(suf or "")
    if suf == "k" then
        n = n * 1e3
    elseif suf == "m" then
        n = n * 1e6
    elseif suf == "b" then
        n = n * 1e9
    elseif suf == "t" then
        n = n * 1e12
    elseif suf == "q" then
        n = n * 1e15
    end
    return math.floor(n + 0.5)
end

local function fmtCompact(n)
    n = tonumber(n) or 0
    if math.abs(n) >= 1e9 then
        return string.format("%.1fB", n / 1e9)
    elseif math.abs(n) >= 1e6 then
        return string.format("%.1fM", n / 1e6)
    elseif math.abs(n) >= 1e3 then
        return string.format("%.1fK", n / 1e3)
    end
    return tostring(math.floor(n))
end

local NOISE_KEY_TOKENS = {
    "timer", "countdown", "cooldown", "elapsed", "duration", "uptime", "timestamp",
    "second", "minute", "hour", "cost", "price", "shop", "store", "buy",
    "reward", "claim", "gift", "goal", "target", "need", "req", "next",
    "max", "cap", "limit", "rate", "permin", "persec", "perhour", "mult",
    "bonus", "boost", "spawn", "check", "robux", "pass", "product", "spent",
    "earned",
}

local function isPlaytimeSecondsKey(rawKey)
    local k = string.lower(tostring(rawKey or "")):gsub("[%s_%-]", "")
    return k == "playtime"
        or k == "totalplaytime"
        or k == "sessionplaytime"
        or k == "timeplayed"
        or k == "playedtime"
        or k == "playtimeseconds"
        or k == "playtimesec"
end

local function isNoiseKey(rawKey)
    local k = string.lower(tostring(rawKey or "")):gsub("[%s_%-]", "")
    if #k == 0 or isPlaytimeSecondsKey(k) then
        return true
    end
    for _, tok in ipairs(NOISE_KEY_TOKENS) do
        if string.find(k, tok, 1, true) then
            return true
        end
    end
    return false
end

-- Mengembalikan (bucket, specificityBonus)
local function classifyKey(rawKey, allowShortP)
    if isNoiseKey(rawKey) then
        return nil, 0
    end
    local k = string.lower(tostring(rawKey or "")):gsub("[%s_%-]", "")

    -- Playtime Coins (P): dukung PlaytimeCoins, TimePoints, TimeCoins, PCoins, PlaytimePoints, PPoints, dll.
    if k == "playtimecoins" or k == "playtimecoin" or k == "pcoins" or k == "pcoin"
        or k == "playtimepoints" or k == "playtimepoint" or k == "ppoints" or k == "ppoint"
        or k == "timepoints" or k == "timepoint" or k == "timecoins" or k == "timecoin"
        or k == "playtimecurrency" or k == "playtimetokens" or k == "playtimetoken" then
        return "playtime_coins", 25
    end
    if allowShortP and (k == "p" or k == "points" or k == "point") then
        return "playtime_coins", 10
    end
    if string.find(k, "playtime", 1, true)
        and (string.find(k, "coin", 1, true) or string.find(k, "point", 1, true)
            or string.find(k, "token", 1, true) or string.find(k, "curr", 1, true)) then
        return "playtime_coins", 15
    end

    if string.find(k, "choco", 1, true) or string.find(k, "cocoa", 1, true) then
        return "chocolate", (k == "chocolate" or k == "choco") and 20 or 10
    end
    if k == "strength" or k == "power" or k == "str" or k == "force" then
        return "strength", 20
    elseif string.find(k, "strength", 1, true) or string.find(k, "power", 1, true) then
        return "strength", 10
    end
    if k == "coins" or k == "coin" or k == "cash" or k == "money" or k == "gold" then
        return "coins", 20
    elseif string.find(k, "cash", 1, true) or string.find(k, "coin", 1, true)
        or string.find(k, "money", 1, true) or string.find(k, "gold", 1, true) then
        return "coins", 10
    end
    if k == "zone" or k == "area" or k == "stage" or k == "world" then
        return "zone", 20
    end
    if k == "rebirths" or k == "rebirth" then
        return "rebirths", 20
    end
    return nil, 0
end

local function isBucketAllowed(bucket, cfg)
    if not bucket then
        return false
    end
    if bucket == "playtime_coins" then
        return cfg.trackTimePoints
    end
    if bucket == "coins" or bucket == "strength" or bucket == "chocolate" or bucket == "zone" or bucket == "rebirths" then
        return cfg.trackCashAndForce
    end
    return true
end

local function recordStat(stats, prios, sources, bucket, rawVal, prio, sourceName, cfg)
    if not isBucketAllowed(bucket, cfg) then
        return
    end
    local n = parseNum(rawVal)
    if not n or n < 0 then
        return
    end
    local curPrio = prios[bucket] or -1
    -- Prioritas lebih tinggi SELALU menang (authoritative ValueBase/Attribute tidak akan tertimpa HUD/Shop!)
    if prio > curPrio then
        stats[bucket] = n
        prios[bucket] = prio
        sources[bucket] = sourceName
    elseif prio == curPrio then
        -- Pada prioritas HUD fallback yang sama, JANGAN ambil MAX (harga shop > saldo)
        if prio <= 50 then
            if stats[bucket] == nil or (n > 0 and (stats[bucket] == 0 or n < stats[bucket])) then
                stats[bucket] = n
                sources[bucket] = sourceName
            end
        else
            if stats[bucket] == nil or stats[bucket] == 0 then
                stats[bucket] = n
                sources[bucket] = sourceName
            end
        end
    end
end

local function decodeCollectionAttr(rawVal, defaultRarity)
    local out = {}
    if type(rawVal) ~= "string" then
        return out
    end
    local trimmed = rawVal:gsub("^%s+", ""):gsub("%s+$", "")
    if #trimmed == 0 or trimmed == "[]" or trimmed == "{}" then
        return out
    end

    local firstChar = string.sub(trimmed, 1, 1)
    if firstChar == "[" or firstChar == "{" then
        local ok, decoded = pcall(function()
            return HttpService:JSONDecode(trimmed)
        end)
        if ok and type(decoded) == "table" then
            local isArray = #decoded > 0
            if isArray then
                for _, entry in ipairs(decoded) do
                    if type(entry) == "string" and #entry > 0 then
                        table.insert(out, { name = entry, rarity = defaultRarity, count = 1 })
                    elseif type(entry) == "table" then
                        local nm = entry.Name or entry.name or entry.Egg or entry.egg or entry.Pet or entry.pet
                            or entry.Mount or entry.mount or entry.Id or entry.id or entry.Type or entry.type
                        if nm and tostring(nm) ~= "" then
                            local cnt = tonumber(entry.Count or entry.count or entry.Qty or entry.qty or entry.Amount or entry.amount) or 1
                            local rar = entry.Rarity or entry.rarity or entry.Tier or entry.tier or defaultRarity
                            local mut = entry.Mutation or entry.mutation or entry.Variant or entry.variant
                            local item = { name = tostring(nm), rarity = tostring(rar), count = math.max(1, math.floor(cnt)) }
                            if mut and tostring(mut) ~= "" then
                                item.mutation = tostring(mut)
                            end
                            table.insert(out, item)
                        end
                    end
                end
            else
                for k, v in pairs(decoded) do
                    local cnt = tonumber(v)
                    if cnt and cnt > 0 then
                        table.insert(out, { name = tostring(k), rarity = defaultRarity, count = math.floor(cnt) })
                    elseif type(v) == "table" then
                        local nm = v.Name or v.name or tostring(k)
                        local rar = v.Rarity or v.rarity or defaultRarity
                        local c2 = tonumber(v.Count or v.count) or 1
                        table.insert(out, { name = tostring(nm), rarity = tostring(rar), count = math.max(1, math.floor(c2)) })
                    end
                end
            end
            return out
        end
    end

    for part in string.gmatch(trimmed, "[^,;|]+") do
        local name = part:gsub("^%s+", ""):gsub("%s+$", "")
        if #name > 0 then
            table.insert(out, { name = name, rarity = defaultRarity, count = 1 })
        end
    end
    return out
end

local SHOP_OR_MODAL_ANCESTORS = {
    "shop", "store", "reward", "claim", "gift", "quest", "index", "codex",
    "catalog", "trade", "popup", "modal", "dialog", "tooltip", "notif",
    "alert", "prompt", "buy", "upgrade", "offer", "pack", "pass", "crate",
    "eggshop", "petshop", "leaderboard", "list", "setting", "code", "spin",
    "wheel", "daily", "calendar", "event", "achievement", "badge",
}

local function isInsideNonHudContainer(inst)
    local cur = inst
    local depth = 0
    while cur and cur ~= lp and depth < 12 do
        if cur:IsA("TextButton") or cur:IsA("ImageButton") then
            return true
        end
        local nm = string.lower(tostring(cur.Name or ""))
        for _, bad in ipairs(SHOP_OR_MODAL_ANCESTORS) do
            if string.find(nm, bad, 1, true) then
                return true
            end
        end
        if cur:IsA("GuiObject") and cur.Visible == false then
            return true
        end
        cur = cur.Parent
        depth = depth + 1
    end
    return false
end

local function isCurrencyHudContainer(inst)
    local cur = inst
    local depth = 0
    while cur and cur ~= lp and depth < 8 do
        local nm = string.lower(tostring(cur.Name or ""))
        if string.find(nm, "hud", 1, true) or string.find(nm, "topbar", 1, true)
            or string.find(nm, "currency", 1, true) or string.find(nm, "currencies", 1, true)
            or string.find(nm, "stats", 1, true) or string.find(nm, "balance", 1, true) then
            return true
        end
        cur = cur.Parent
        depth = depth + 1
    end
    return false
end

-- ==================== VERIFIED AUTO-ACTION ENGINE (OPT-IN VIA _G.NAATH_SETTINGS) ====================
local cachedModules = {}
local function getEggModule(modName)
    if cachedModules[modName] ~= nil then
        return cachedModules[modName] or nil
    end
    for _, folderName in ipairs({ "EggGame", "Shared" }) do
        local parentFolder = RS:FindFirstChild(folderName)
        local mod = parentFolder and parentFolder:FindFirstChild(modName)
        if mod and mod:IsA("ModuleScript") then
            local ok, data = pcall(require, mod)
            if ok and type(data) == "table" then
                cachedModules[modName] = data
                return data
            end
        end
    end
    cachedModules[modName] = false
    return nil
end

local function getEggRemote(name)
    local eg = RS:FindFirstChild("EggGame")
    local rems = eg and eg:FindFirstChild("Remotes")
    return rems and rems:FindFirstChild(name) or nil
end

local autoState = {
    lastSweepAt = 0,
    lastDailyAttemptAt = 0,
    lastOfflineClaimAt = 0,
    lastEquipBestAt = 0,
    lastShopAttemptAt = 0,
    redeemedCodes = {},
    chopsCount = 0,
    tutRunning = false,
    tutFailed = false,
    tutStatus = "",
    walkActivity = "",
    freeGiftAttempted = false,
    settingsDirty = false,
    origWalkSpeed = nil,
    walkSpeedApplied = false,
}

local function applyCustomWalkSpeed(cfg)
    if not lp then lp = Players.LocalPlayer end
    local char = lp and lp.Character
    local hum = char and char:FindFirstChildOfClass("Humanoid")
    if not hum then return end
    local targetSpd = tonumber(cfg and cfg.walkSpeed) or 0
    if targetSpd > 0 then
        if autoState.origWalkSpeed == nil then
            local okS, curS = pcall(function() return hum.WalkSpeed end)
            autoState.origWalkSpeed = (okS and tonumber(curS) and curS > 0) and curS or 16
        end
        pcall(function() hum.WalkSpeed = targetSpd end)
        autoState.walkSpeedApplied = true
    elseif autoState.walkSpeedApplied then
        local restore = tonumber(autoState.origWalkSpeed) or 16
        pcall(function() hum.WalkSpeed = restore end)
        autoState.walkSpeedApplied = false
    end
end

-- Zero-restart live hot-reload hook invoked by NaathFarm live bridge when Game Settings change
_G.__NAATH_APPLY_SETTINGS = function()
    if not running then return end
    autoState.settingsDirty = true
    autoState.lastSweepAt = 0
    autoState.lastShopAttemptAt = 0
    local cfgNow = readSettings()
    if cfgNow.autoTutorial then
        autoState.tutFailed = false
    end
    applyCustomWalkSpeed(cfgNow)
    print("[LOG] [CT_AUTO] Applied Game Settings LIVE (zero restart)")
end

local function readLiveBalances(pCoinsIn, coinsIn)
    local pBal = tonumber(pCoinsIn) or 0
    local cBal = tonumber(coinsIn) or 0
    if not lp then return pBal, cBal end
    if pBal <= 0 then
        local attrTp = parseNum(lp:GetAttribute("TimePoints"))
        if attrTp and attrTp > 0 then
            pBal = attrTp
        end
    end
    if cBal <= 0 then
        local ls = lp:FindFirstChild("leaderstats")
        local cashVal = ls and (ls:FindFirstChild("Cash") or ls:FindFirstChild("Coins"))
        if cashVal and cashVal:IsA("ValueBase") then
            local okV, rawV = pcall(function() return cashVal.Value end)
            local parsed = okV and parseNum(rawV) or nil
            if parsed and parsed > 0 then
                cBal = parsed
            end
        end
        if cBal <= 0 then
            local attrC = parseNum(lp:GetAttribute("Cash")) or parseNum(lp:GetAttribute("Coins"))
            if attrC and attrC > 0 then
                cBal = attrC
            end
        end
    end
    return pBal, cBal
end

local function hasAnyAutoEnabled(cfg)
    return cfg.autoDaily
        or cfg.autoFreeGift
        or cfg.autoOfflineClaim
        or cfg.autoClaimQuests
        or cfg.autoEquipBestPets
        or cfg.autoTutorial
        or cfg.autoChop
        or cfg.autoCollectMutated
        or cfg.autoCollectBestFruit
        or cfg.autoCollectFruits
        or cfg.autoFeedIncubator
        or cfg.autoHatchEggs
        or cfg.autoTrain
        or cfg.autoBuyAxe
        or cfg.autoBuyMounts
        or cfg.autoUpgradeGarden
        or cfg.autoUpgradeTrain
        or #(cfg.redeemCodes:gsub("%s+", "")) > 0
end

local function runMaintenanceSweep(cfg, pCoins, coins)
    if not lp then return end
    local now = os.clock()
    if now - autoState.lastSweepAt < cfg.actionIntervalSec then
        return
    end
    autoState.lastSweepAt = now

    -- 1) Free Gift (zero-spend, one-time attempt per session to avoid community-join notify spam)
    if cfg.autoFreeGift and not autoState.freeGiftAttempted and lp:GetAttribute("FreeGiftClaimed") ~= true then
        autoState.freeGiftAttempted = true
        local rem = getEggRemote("FreeGift")
        if rem and rem:IsA("RemoteEvent") then
            local ok = pcall(function() rem:FireServer("claim") end)
            if ok then print("[LOG] [CT_AUTO] Claimed FreeGift") end
        end
    end

    -- 2) Offline Earnings (free claim only — never touches OfflineX2 Robux offer)
    if cfg.autoOfflineClaim and (now - autoState.lastOfflineClaimAt >= 300) then
        local rem = getEggRemote("OfflineEarnings")
        if rem and rem:IsA("RemoteEvent") then
            autoState.lastOfflineClaimAt = now
            pcall(function() rem:FireServer("claim") end)
        end
    end

    -- 3) Daily Gift (zero-spend when DailyNext is ready)
    if cfg.autoDaily and (now - autoState.lastDailyAttemptAt >= 60) then
        local nextAt = tonumber(lp:GetAttribute("DailyNext")) or 0
        local okT, srvNow = pcall(function() return workspace:GetServerTimeNow() end)
        local curSrv = (okT and tonumber(srvNow)) or os.time()
        if nextAt <= 0 or curSrv >= nextAt then
            local rf = getEggRemote("Daily")
            if rf and rf:IsA("RemoteFunction") then
                autoState.lastDailyAttemptAt = now
                local ok, res = pcall(function() return rf:InvokeServer("claim") end)
                if ok and res ~= nil and res ~= false then
                    print("[LOG] [CT_AUTO] Claimed Daily Gift")
                end
            end
        end
    end

    -- 4) Claim Completed Quests (zero-spend)
    if cfg.autoClaimQuests then
        local rem = getEggRemote("ClaimQuest")
        if rem and rem:IsA("RemoteEvent") then
            pcall(function() rem:FireServer("All") end)
        end
    end

    -- 5) Equip Best Pets (zero-spend, throttled >= 60s)
    if cfg.autoEquipBestPets and (now - autoState.lastEquipBestAt >= 60) then
        local rem = getEggRemote("EquipBestPets")
        if rem and rem:IsA("RemoteEvent") then
            autoState.lastEquipBestAt = now
            pcall(function() rem:FireServer() end)
        end
    end

    -- 6) Custom Promo Codes (once per session per code)
    if #cfg.redeemCodes > 0 then
        local rf = getEggRemote("Code")
        if rf and rf:IsA("RemoteFunction") then
            for rawCode in string.gmatch(cfg.redeemCodes, "[^,;%s]+") do
                local code = rawCode:gsub("^%s+", ""):gsub("%s+$", "")
                if #code > 0 and not autoState.redeemedCodes[code] then
                    autoState.redeemedCodes[code] = true
                    local ok, res = pcall(function() return rf:InvokeServer(code) end)
                    if ok then
                        print("[LOG] [CT_AUTO] Redeemed code '" .. code .. "' -> " .. tostring(res))
                    end
                end
            end
        end
    end

    -- 7) Opt-In Auto-Shop Actions (throttled >= 30s, strictly respecting Currency Reserves!)
    if (cfg.autoBuyAxe or cfg.autoBuyMounts or cfg.autoUpgradeGarden or cfg.autoUpgradeTrain) and (now - autoState.lastShopAttemptAt >= 30) then
        autoState.lastShopAttemptAt = now
        -- Decouple shop balances from TrackStats display toggles so Auto-Shop still works if display is hidden
        pCoins, coins = readLiveBalances(pCoins, coins)

        -- 7a) Auto-Buy Next Axe (spends TimePoints P above ctTimePointsReserve)
        if cfg.autoBuyAxe then
            local C = getEggModule("Config")
            local axesList = C and type(C.Axes) == "table" and C.Axes.List
            local rf = getEggRemote("AxeShop")
            if type(axesList) == "table" and rf and rf:IsA("RemoteFunction") then
                local curLv = math.max(0, math.floor(tonumber(lp:GetAttribute("AxeLevel")) or 0))
                local nextIdx = curLv + 1
                local nextAxe = (nextIdx >= 1 and nextIdx <= #axesList) and axesList[nextIdx] or nil
                if type(nextAxe) == "table" then
                    local price = tonumber(nextAxe.Price) or 0
                    if price > 0 and (pCoins - price) >= cfg.timePointsReserve then
                        local ok, res = pcall(function() return rf:InvokeServer("Buy", nextIdx) end)
                        if ok and res ~= false then
                            print(string.format("[LOG] [CT_AUTO] Bought Axe #%d (%s) for %d P", nextIdx, tostring(nextAxe.Name or nextAxe.Key), price))
                            pcall(function() rf:InvokeServer("Equip", nextIdx) end)
                        end
                    end
                end
            end
        end

        -- 7b) Auto-Buy Rotating Mounts (spends Cash above ctCashReserve)
        if cfg.autoBuyMounts then
            local M = getEggModule("Mounts")
            local rf = getEggRemote("MountShop")
            if type(M) == "table" and rf and rf:IsA("RemoteFunction") then
                local ownedSet = {}
                local ownedEntries = decodeCollectionAttr(lp:GetAttribute("MountsOwned"), "Mythic")
                for _, e in ipairs(ownedEntries) do
                    ownedSet[e.name] = true
                end
                local lobby = workspace:FindFirstChild("Lobby")
                local shopModel = lobby and lobby:FindFirstChild("MountShop")
                local onSaleRaw = shopModel and shopModel:GetAttribute("OnSale")
                local stockKeys = {}
                if type(onSaleRaw) == "string" and #onSaleRaw > 0 then
                    for k in string.gmatch(onSaleRaw, "[^,]+") do
                        local trimmed = k:gsub("^%s+", ""):gsub("%s+$", "")
                        if #trimmed > 0 then table.insert(stockKeys, trimmed) end
                    end
                elseif type(M.currentShopSet) == "function" then
                    local okS, curSet = pcall(M.currentShopSet)
                    if okS and type(curSet) == "table" then
                        for _, k in ipairs(curSet) do table.insert(stockKeys, tostring(k)) end
                    end
                end
                for _, key in ipairs(stockKeys) do
                    if not ownedSet[key] then
                        local info = type(M.byKey) == "table" and M.byKey[key]
                        local price = nil
                        if type(M.shopPrice) == "function" then
                            local okP, pVal = pcall(M.shopPrice, key)
                            if okP then price = tonumber(pVal) end
                        end
                        if not price and type(info) == "table" then
                            price = tonumber(info.Price or info.Cost)
                        end
                        if price and price > 0 and (coins - price) >= cfg.cashReserve then
                            local okB, res = pcall(function() return rf:InvokeServer("Buy", key) end)
                            if okB and res ~= false then
                                ownedSet[key] = true
                                coins = coins - price
                                print(string.format("[LOG] [CT_AUTO] Bought Mount %s for %s Cash", key, fmtCompact(price)))
                                pcall(function() rf:InvokeServer("Equip", key) end)
                            end
                        end
                    end
                end
            end
        end

        -- 7c) Auto Unlock & Upgrade Mutation Garden (spends Cash above ctCashReserve)
        if cfg.autoUpgradeGarden then
            local C = getEggModule("Config")
            local gCfg = C and type(C.Garden) == "table" and C.Garden
            local rf = getEggRemote("Garden")
            if gCfg and gCfg.Enabled ~= false and rf and rf:IsA("RemoteFunction") then
                local isUnlocked = lp:GetAttribute("GardenOn") == true
                if not isUnlocked then
                    local unlockPrice = tonumber(gCfg.UnlockPrice) or 50
                    if (coins - unlockPrice) >= cfg.cashReserve then
                        local okU, res = pcall(function() return rf:InvokeServer("Unlock") end)
                        if okU and res ~= false then
                            coins = coins - unlockPrice
                            print("[LOG] [CT_AUTO] Unlocked Mutation Garden (" .. tostring(unlockPrice) .. " Cash)")
                        end
                    end
                else
                    local luckLv = math.max(0, math.floor(tonumber(lp:GetAttribute("GardenLuck")) or 0))
                    local speedLv = math.max(0, math.floor(tonumber(lp:GetAttribute("GardenSpeed")) or 0))
                    local nextLuck = type(gCfg.Luck) == "table" and gCfg.Luck[luckLv + 1]
                    local nextSpeed = type(gCfg.Speed) == "table" and gCfg.Speed[speedLv + 1]
                    local candKind, candPrice = nil, nil
                    if type(nextLuck) == "table" and tonumber(nextLuck.Price) then
                        candKind, candPrice = "Luck", tonumber(nextLuck.Price)
                    end
                    if type(nextSpeed) == "table" and tonumber(nextSpeed.Price) then
                        local sp = tonumber(nextSpeed.Price)
                        if not candPrice or sp < candPrice then
                            candKind, candPrice = "Speed", sp
                        end
                    end
                    if candKind and candPrice and (coins - candPrice) >= cfg.cashReserve then
                        local okG, res = pcall(function() return rf:InvokeServer("Upgrade", candKind) end)
                        if okG and res ~= false then
                            coins = coins - candPrice
                            print(string.format("[LOG] [CT_AUTO] Upgraded Garden %s (%s Cash)", candKind, fmtCompact(candPrice)))
                        end
                    end
                end
            end
        end

        -- 7d) Auto Upgrade Training Log (spends Cash above ctCashReserve via verified TrainUpgrade remote)
        if cfg.autoUpgradeTrain and coins > cfg.cashReserve then
            local tuRem = getEggRemote("TrainUpgrade")
            if tuRem and tuRem:IsA("RemoteEvent") then
                local okU = pcall(function() tuRem:FireServer() end)
                if okU then
                    print("[LOG] [CT_AUTO] Attempted Training Log upgrade")
                end
            end
        end
    end
end

local function getInstPos(inst)
    if not inst then return nil end
    if inst:IsA("Attachment") then
        return inst.WorldPosition
    elseif inst:IsA("BasePart") then
        return inst.Position
    elseif inst:IsA("Model") then
        local ok, piv = pcall(function() return inst:GetPivot() end)
        if ok and piv then return piv.Position end
    end
    local part = inst:FindFirstChildWhichIsA("BasePart", true)
    return part and part.Position or nil
end

local function horizDist(a, b)
    if not a or not b then return math.huge end
    local dx = a.X - b.X
    local dz = a.Z - b.Z
    return math.sqrt(dx * dx + dz * dz)
end

local MUTATION_TIERS = {
    { key = "celestial", score = 560 },
    { key = "void", score = 550 },
    { key = "cosmic", score = 540 },
    { key = "galactic", score = 530 },
    { key = "divine", score = 520 },
    { key = "glitch", score = 510 },
    { key = "corrupted", score = 505 },
    { key = "prismatic", score = 500 },
    { key = "rainbow", score = 490 },
    { key = "aurora", score = 460 },
    { key = "starlight", score = 450 },
    { key = "bloodmoon", score = 440 },
    { key = "diamond", score = 420 },
    { key = "crystal", score = 410 },
    { key = "emerald", score = 400 },
    { key = "ruby", score = 390 },
    { key = "golden", score = 340 },
    { key = "gold", score = 330 },
    { key = "chocolate", score = 320 },
    { key = "choco", score = 315 },
    { key = "christmas", score = 310 },
    { key = "festive", score = 305 },
    { key = "candy", score = 300 },
    { key = "plasma", score = 290 },
    { key = "electric", score = 285 },
    { key = "magma", score = 280 },
    { key = "lava", score = 275 },
    { key = "frozen", score = 260 },
    { key = "frost", score = 255 },
    { key = "ice", score = 250 },
    { key = "neon", score = 240 },
    { key = "shiny", score = 235 },
    { key = "shadow", score = 230 },
    { key = "toxic", score = 225 },
    { key = "radioactive", score = 225 },
    { key = "silver", score = 210 },
    { key = "mutated", score = 200 },
}

local RARITY_RANK_MAP = {
    common = 10,
    uncommon = 20,
    rare = 30,
    epic = 40,
    legendary = 50,
    mythic = 60,
    godly = 70,
    divine = 80,
    secret = 90,
    celestial = 100,
}

local fruitConfigCache = nil
local function getFruitConfigScore(fruitKey)
    if not fruitKey or #fruitKey == 0 then return 0 end
    if fruitConfigCache == nil then
        fruitConfigCache = {}
        local function indexTable(tbl)
            if type(tbl) ~= "table" then return end
            for idx, entry in ipairs(tbl) do
                if type(entry) == "table" then
                    local nm = entry.Key or entry.Name or entry.Id or entry.Fruit
                    if nm then
                        local v = tonumber(entry.Value or entry.Price or entry.Worth or entry.Power or entry.FeedValue or entry.Growth or entry.XP or entry.Tier)
                        local sc = (v and v > 0) and v or (idx * 25)
                        fruitConfigCache[string.lower(tostring(nm))] = sc
                    end
                elseif type(entry) == "string" then
                    fruitConfigCache[string.lower(entry)] = idx * 25
                end
            end
            for k, entry in pairs(tbl) do
                if type(k) == "string" and type(entry) == "table" then
                    local v = tonumber(entry.Value or entry.Price or entry.Worth or entry.Power or entry.FeedValue or entry.Growth or entry.XP or entry.Tier or entry.Order)
                    if v and v > 0 then
                        fruitConfigCache[string.lower(k)] = v
                    end
                    local nm = entry.Name or entry.Key
                    if nm and v and v > 0 then
                        fruitConfigCache[string.lower(tostring(nm))] = v
                    end
                end
            end
        end
        local C = getEggModule("Config")
        if type(C) == "table" then
            indexTable(C.Fruits)
            indexTable(C.Fruit)
            indexTable(C.Trees)
            if type(C.Fruits) == "table" then
                indexTable(C.Fruits.List)
                indexTable(C.Fruits.ByKey)
            end
        end
        local F = getEggModule("Fruits")
        if type(F) == "table" then
            indexTable(F)
            indexTable(F.List)
            indexTable(F.byKey)
            indexTable(F.ByKey)
        end
    end
    return fruitConfigCache[string.lower(tostring(fruitKey))] or 0
end

local function matchesMutationFilter(filterStr, mutName, displayText, giantPct)
    local cleaned = tostring(filterStr or ""):gsub("^%s+", ""):gsub("%s+$", "")
    if #cleaned == 0 then return true end
    local hay = string.lower(tostring(mutName or "") .. " " .. tostring(displayText or "") .. (giantPct > 0 and " giant" or ""))
    for tok in string.gmatch(cleaned, "[^,;]+") do
        local kw = string.lower(tok:gsub("^%s+", ""):gsub("%s+$", ""))
        if #kw > 0 and string.find(hay, kw, 1, true) then
            return true
        end
    end
    return false
end

local function inspectFruitMeta(inst, cfg)
    local displayText = tostring(inst and inst.Name or "")
    local pr = inst and inst:FindFirstChildWhichIsA("ProximityPrompt", true)
    if pr then
        local ot = tostring(pr.ObjectText or "")
        local at = tostring(pr.ActionText or "")
        if #ot > 0 then displayText = ot end
        if #at > 0 and not string.find(displayText, at, 1, true) then
            displayText = displayText .. " " .. at
        end
    end
    local lowText = string.lower(displayText)

    -- 1. Mutation & Giant detection (authoritative attributes first, text fallback second)
    local mutName = ""
    local mutScore = 0
    local giantPct = 0
    local fruitKey = ""
    local rarityText = ""
    local numericVal = 0

    local okA, attrs = pcall(function() return inst:GetAttributes() end)
    if okA and type(attrs) == "table" then
        for _, k in ipairs({ "Mutation", "Variant", "Mut", "MutationName", "Effect", "Special" }) do
            local v = attrs[k]
            if type(v) == "string" then
                local trimmed = v:gsub("^%s+", ""):gsub("%s+$", "")
                local lv = string.lower(trimmed)
                if #trimmed > 0 and lv ~= "normal" and lv ~= "none" and lv ~= "default" then
                    mutName = trimmed
                    break
                end
            end
        end
        if #mutName == 0 then
            for _, k in ipairs({ "IsMutated", "Mutated", "Rainbow", "Golden", "Gold", "Diamond", "Chocolate", "Frozen", "Cosmic", "Galactic", "Void", "Glitch", "Shiny" }) do
                if attrs[k] == true then
                    mutName = k
                    break
                end
            end
        end
        for _, k in ipairs({ "Giant", "GiantBonus", "SizeBonus" }) do
            local g = tonumber(attrs[k])
            if g and g > giantPct then
                giantPct = g
            end
        end
        for _, k in ipairs({ "Fruit", "FruitType", "FruitKey", "FruitName", "TreeType", "Type", "ItemName" }) do
            local v = attrs[k]
            if type(v) == "string" and #v > 0 then
                fruitKey = v
                break
            end
        end
        for _, k in ipairs({ "Rarity", "TierName", "Quality" }) do
            local v = attrs[k]
            if type(v) == "string" and #v > 0 then
                rarityText = v
                break
            end
        end
        for _, k in ipairs({ "Value", "Worth", "Price", "FeedValue", "Feed", "Growth", "Power", "XP", "Tier", "RarityRank", "FruitTier", "Zone", "Level", "Weight", "Size", "Multiplier", "MaxHealth", "Health" }) do
            local n = tonumber(attrs[k])
            if n and n > 0 then
                local weighted = n
                if k == "Tier" or k == "RarityRank" or k == "FruitTier" or k == "Zone" then
                    weighted = n * 1000
                end
                if weighted > numericVal then
                    numericVal = weighted
                end
            end
        end
    end

    if giantPct <= 0 then
        local gMatch = string.match(lowText, "giant%s*%+?(%d+)%%?")
        if gMatch then
            giantPct = tonumber(gMatch) or 100
        elseif string.find(lowText, "giant", 1, true) then
            giantPct = 100
        end
    end

    local mutLow = string.lower(mutName)
    for _, spec in ipairs(MUTATION_TIERS) do
        if (#mutLow > 0 and string.find(mutLow, spec.key, 1, true))
            or (#mutName == 0 and string.find(lowText, spec.key, 1, true)) then
            if #mutName == 0 then
                mutName = spec.key
            end
            if spec.score > mutScore then
                mutScore = spec.score
            end
            break
        end
    end
    if #mutName > 0 and mutScore == 0 then
        mutScore = 250
    end
    if giantPct > 0 then
        mutScore = mutScore + math.min(250, math.floor(giantPct))
    end

    local includeGiant = (cfg == nil) or (cfg.includeGiantAsMutated ~= false)
    local rawSpecial = (#mutName > 0) or (includeGiant and giantPct > 0)
    local filterOk = (cfg == nil) or matchesMutationFilter(cfg.mutatedFruitFilter, mutName, displayText, giantPct)
    local isMutated = rawSpecial and filterOk

    -- 2. Base Fruit Quality Score (Config table + Numeric attributes + Rarity rank)
    local cfgScore = getFruitConfigScore(fruitKey)
    if cfgScore == 0 and #displayText > 0 then
        cfgScore = getFruitConfigScore(displayText)
    end
    local rarRank = 0
    local rarHay = string.lower(rarityText .. " " .. displayText)
    for rKey, rVal in pairs(RARITY_RANK_MAP) do
        if string.find(rarHay, rKey, 1, true) and rVal > rarRank then
            rarRank = rVal
        end
    end
    local baseScore = cfgScore
    if numericVal > baseScore then baseScore = numericVal end
    baseScore = baseScore + (rarRank * 100)
    if baseScore <= 0 then
        baseScore = 1
    end

    return {
        isMutated = isMutated,
        mutName = mutName,
        mutScore = mutScore,
        giantPct = giantPct,
        baseScore = baseScore,
        displayName = (#fruitKey > 0 and (#mutName > 0 and (mutName .. " " .. fruitKey) or fruitKey)) or displayText,
    }
end

local function compareFruitCandidates(a, b, prioMode)
    if not b then return true end
    if prioMode == "Nearest" then
        if math.abs(a.dist - b.dist) > 1.5 then return a.dist < b.dist end
        if a.meta.isMutated ~= b.meta.isMutated then return a.meta.isMutated end
        return a.meta.baseScore > b.meta.baseScore
    elseif prioMode == "Best Fruit First -> Mutated" then
        if a.meta.baseScore ~= b.meta.baseScore then return a.meta.baseScore > b.meta.baseScore end
        if a.meta.isMutated ~= b.meta.isMutated then return a.meta.isMutated end
        if a.meta.mutScore ~= b.meta.mutScore then return a.meta.mutScore > b.meta.mutScore end
        return a.dist < b.dist
    else
        -- Default: "Mutated First -> Best Fruit" (and "Mutated Only")
        if a.meta.isMutated ~= b.meta.isMutated then return a.meta.isMutated end
        if a.meta.isMutated and a.meta.mutScore ~= b.meta.mutScore then
            return a.meta.mutScore > b.meta.mutScore
        end
        if a.meta.baseScore ~= b.meta.baseScore then
            return a.meta.baseScore > b.meta.baseScore
        end
        return a.dist < b.dist
    end
end

local function findStandingTree(hrpPos, cfg)
    local ok, tagged = pcall(function() return CollectionService:GetTagged("FruitTree") end)
    if not ok or type(tagged) ~= "table" then return nil, math.huge, nil end
    local myUid = lp and lp.UserId or 0
    local maxDist = (cfg and cfg.fruitMaxWalkDist) or 250
    local prioMode = (cfg and cfg.fruitPriority) or "Mutated First -> Best Fruit"
    local best = nil
    local fallbackNearest = nil
    for _, tree in ipairs(tagged) do
        if tree and tree.Parent then
            local st = tree:GetAttribute("State")
            local onlyFor = tree:GetAttribute("OnlyFor")
            if (st == nil or st == "Standing") and (onlyFor == nil or onlyFor == myUid) then
                local okP, piv = pcall(function() return tree:GetPivot() end)
                if okP and piv then
                    local d = horizDist(piv.Position, hrpPos)
                    local meta = inspectFruitMeta(tree, cfg)
                    local cand = { inst = tree, dist = d, meta = meta }
                    if not fallbackNearest or d < fallbackNearest.dist then
                        fallbackNearest = cand
                    end
                    if d <= maxDist then
                        if compareFruitCandidates(cand, best, prioMode) then
                            best = cand
                        end
                    end
                end
            end
        end
    end
    local chosen = best or fallbackNearest
    if chosen then
        return chosen.inst, chosen.dist, chosen.meta
    end
    return nil, math.huge, nil
end

local function ensureAxeEquipped(char)
    if not char or not lp then return false end
    for _, child in ipairs(char:GetChildren()) do
        if child:IsA("Tool") then
            local okT, hasTag = pcall(function() return CollectionService:HasTag(child, "EggGameAxe") end)
            if (okT and hasTag) or string.find(string.lower(child.Name), "axe", 1, true) then
                return true
            end
        end
    end
    local bp = lp:FindFirstChild("Backpack")
    local hum = char:FindFirstChildOfClass("Humanoid")
    if bp and hum then
        for _, child in ipairs(bp:GetChildren()) do
            if child:IsA("Tool") then
                local okT, hasTag = pcall(function() return CollectionService:HasTag(child, "EggGameAxe") end)
                if (okT and hasTag) or string.find(string.lower(child.Name), "axe", 1, true) then
                    pcall(function() hum:EquipTool(child) end)
                    return true
                end
            end
        end
    end
    return false
end

local function triggerPromptSafe(pr)
    if not pr or not pr:IsA("ProximityPrompt") then return false end
    if type(fireproximityprompt) == "function" then
        local ok = pcall(fireproximityprompt, pr)
        if ok then return true end
    end
    local okB = pcall(function()
        pr:InputHoldBegin()
        task.wait(math.min(0.35, tonumber(pr.HoldDuration) or 0.15) + 0.05)
        pr:InputHoldEnd()
    end)
    return okB
end

local function findMyPlot()
    if not lp then return nil end
    local plots = workspace:FindFirstChild("Plots")
    if not plots then return nil end
    local myUid = lp.UserId
    local myPlotId = lp:GetAttribute("PlotId")
    for _, p in ipairs(plots:GetChildren()) do
        if p:GetAttribute("OwnerUserId") == myUid then
            return p
        end
    end
    if myPlotId ~= nil then
        for _, p in ipairs(plots:GetChildren()) do
            if tostring(p:GetAttribute("PlotId") or "") == tostring(myPlotId) or p.Name == tostring(myPlotId) then
                return p
            end
        end
    end
    return nil
end

local lastFruitLogInst = nil
local lastFruitLogAt = 0

local function findPriorityGroundFruit(hrpPos, cfg)
    if not lp or not hrpPos then return nil, math.huge, nil end
    local gf = workspace:FindFirstChild("GroundFruits")
    if not gf then return nil, math.huge, nil end
    local myUid = lp.UserId
    local maxDist = (cfg and cfg.fruitMaxWalkDist) or 250
    local prioMode = (cfg and cfg.fruitPriority) or "Mutated First -> Best Fruit"
    local wantMutated = (cfg.autoCollectMutated or cfg.autoCollectBestFruit or cfg.autoCollectFruits)
    local wantNormal = (prioMode ~= "Mutated Only") and (cfg.autoCollectBestFruit or cfg.autoCollectFruits)
    local best = nil
    for _, ch in ipairs(gf:GetChildren()) do
        if ch and ch.Parent then
            local onlyFor = ch:GetAttribute("OnlyFor")
            local ownerId = ch:GetAttribute("OwnerUserId")
            -- Allow own drops OR unowned public ground drops; NEVER touch another player's private/tutorial drop
            local allowedOwner = (onlyFor == nil or onlyFor == myUid) and (ownerId == nil or ownerId == myUid)
            if allowedOwner then
                local pos = getInstPos(ch)
                if pos then
                    local d = horizDist(pos, hrpPos)
                    if d <= maxDist then
                        local meta = inspectFruitMeta(ch, cfg)
                        local eligible = (meta.isMutated and wantMutated) or ((not meta.isMutated) and wantNormal)
                        if eligible then
                            local cand = { inst = ch, dist = d, meta = meta }
                            if compareFruitCandidates(cand, best, prioMode) then
                                best = cand
                            end
                        end
                    end
                end
            end
        end
    end
    if best then
        local now = os.clock()
        if best.inst ~= lastFruitLogInst or (now - lastFruitLogAt) >= 8 then
            lastFruitLogInst = best.inst
            lastFruitLogAt = now
            print(string.format(
                "[LOG] [CT_FRUIT] Target: %s (mut=%s, giant=%d%%, score=%d, dist=%.1fst, prio=%s)",
                tostring(best.meta.displayName),
                #best.meta.mutName > 0 and best.meta.mutName or "none",
                best.meta.giantPct,
                best.meta.baseScore,
                best.dist,
                prioMode
            ))
        end
        return best.inst, best.dist, best.meta
    end
    return nil, math.huge, nil
end

local function findFruitToolInInventory(cfg)
    if not lp then return nil end
    local keepMut = (cfg == nil) or (cfg.keepMutatedFruits ~= false)
    for _, container in ipairs({ lp.Character, lp:FindFirstChild("Backpack") }) do
        if container then
            for _, ch in ipairs(container:GetChildren()) do
                if ch:IsA("Tool") and ch:GetAttribute("Fruit") ~= nil then
                    if not keepMut then
                        return ch
                    end
                    local meta = inspectFruitMeta(ch, cfg)
                    if not meta.isMutated then
                        return ch
                    end
                end
            end
        end
    end
    return nil
end

local function findPlotEggPrompt(plot)
    if not plot then return nil end
    local incs = plot:FindFirstChild("Incubators")
    local inc1 = incs and incs:FindFirstChild("Incubator1")
    local cp = inc1 and inc1:FindFirstChild("ControlPanel")
    local att = cp and cp:FindFirstChild("PromptAttachment")
    local pr = att and att:FindFirstChild("EggPrompt")
    if pr and pr:IsA("ProximityPrompt") then return pr end
    for _, d in ipairs(plot:GetDescendants()) do
        if d:IsA("ProximityPrompt") and d.Name == "EggPrompt" then
            return d
        end
    end
    return nil
end

local function findReadyPenEgg(plot)
    if not plot or not lp then return nil end
    local eggsFolder = plot:FindFirstChild("Eggs")
    if not eggsFolder then return nil end
    local myUid = lp.UserId
    for _, ch in ipairs(eggsFolder:GetChildren()) do
        if ch:IsA("Model") and ch:GetAttribute("Ready") == true then
            local ownerId = ch:GetAttribute("OwnerUserId")
            if ownerId == nil or ownerId == myUid then
                return ch
            end
        end
    end
    return nil
end

local function getPlotTrainingSpot(plot)
    if not plot then return nil, nil end
    local base = plot:FindFirstChild("Base")
    local tr = base and base:FindFirstChild("Training")
    if not tr then return nil, nil end
    local spot = tr:FindFirstChild("TrainingSpot") or tr:FindFirstChild("TrainingPad")
    return tr, getInstPos(spot) or getInstPos(tr)
end

local walkStallPos = nil
local walkStallSince = 0
local function walkStepToward(char, hrp, hum, targetPos, stopDist)
    if not hrp or not hum or not targetPos then return false end
    local curPos = hrp.Position
    local d = horizDist(curPos, targetPos)
    if d <= (stopDist or 6.5) then
        walkStallPos = nil
        return true
    end
    local dx = targetPos.X - curPos.X
    local dz = targetPos.Z - curPos.Z
    local stepLen = math.min(24, math.max(1, d - (stopDist or 6.5) * 0.5))
    local scale = stepLen / math.max(d, 0.01)
    local waypoint = Vector3.new(curPos.X + dx * scale, targetPos.Y, curPos.Z + dz * scale)
    pcall(function() hum:MoveTo(waypoint) end)
    local now = os.clock()
    if walkStallPos == nil or horizDist(curPos, walkStallPos) >= 1.2 then
        walkStallPos = curPos
        walkStallSince = now
    elseif (now - walkStallSince) >= 2.2 then
        pcall(function() hum.Jump = true end)
        walkStallSince = now
    end
    return false
end

-- Dedicated lightweight Walk-Only Gameplay worker (ZERO teleports — anti-ban safe!)
task.spawn(function()
    task.wait(5)
    while running do
        local cfg = readSettings()
        if not cfg.autoTutorial then
            autoState.tutFailed = false
            autoState.tutStatus = ""
        elseif not autoState.tutFailed then
            if not lp then lp = Players.LocalPlayer end
            local tutStep = tostring(lp and lp:GetAttribute("TutorialStep") or "")
            if tutStep ~= "" then
                if type(NAATH_CHOPTREE_AUTO_TUTORIAL) == "function" then
                    autoState.tutRunning = true
                    autoState.tutStatus = "Tutorial: " .. tutStep
                    local okCall, tutOk, tutReason = pcall(
                        NAATH_CHOPTREE_AUTO_TUTORIAL,
                        function(msg) print("[LOG] [CT_TUT] " .. tostring(msg)) end,
                        150,
                        function() return running and readSettings().autoTutorial end,
                        function(st) autoState.tutStatus = tostring(st or "") end
                    )
                    autoState.tutRunning = false
                    if not okCall or not tutOk then
                        autoState.tutFailed = true
                        autoState.tutStatus = ""
                        print("[LOG] [CT_TUT] Auto-Tutorial berhenti: " .. tostring(okCall and tutReason or tutOk))
                    else
                        autoState.tutStatus = ""
                    end
                else
                    autoState.tutFailed = true
                    print("[LOG] [CT_TUT] Helper NAATH_CHOPTREE_AUTO_TUTORIAL tidak tersedia di sesi ini — restart tab.")
                end
            else
                autoState.tutStatus = ""
            end
        end

        local anyFruitCollect = cfg.autoCollectMutated or cfg.autoCollectBestFruit or cfg.autoCollectFruits
        local anyWalk = cfg.autoFeedIncubator or anyFruitCollect or cfg.autoHatchEggs or cfg.autoChop or cfg.autoTrain
        applyCustomWalkSpeed(cfg)
        if not anyWalk then
            autoState.walkActivity = ""
            task.wait(1.5)
        else
            local acted = false
            pcall(function()
                if not lp then lp = Players.LocalPlayer end
                local char = lp and lp.Character
                local hrp = char and char:FindFirstChild("HumanoidRootPart")
                local hum = char and char:FindFirstChildOfClass("Humanoid")
                if not hrp or not hum then return end
                local myPlot = findMyPlot()

                -- Priority 1: Auto-Collect Priority Ground Fruits (Mutated First -> Best Fruit!)
                -- Always checks mutated/priority ground drops BEFORE feeding/chopping so rare drops aren't missed!
                if not acted and anyFruitCollect then
                    local fruitInst, _, fruitMeta = findPriorityGroundFruit(hrp.Position, cfg)
                    if fruitInst then
                        local fPos = getInstPos(fruitInst)
                        if fPos then
                            acted = true
                            local tag = (fruitMeta and fruitMeta.isMutated) and "Mutated" or "Best"
                            local fname = fruitMeta and fruitMeta.displayName or "Fruit"
                            autoState.walkActivity = "Collecting " .. tag .. ": " .. string.sub(tostring(fname), 1, 24)
                            if walkStepToward(char, hrp, hum, fPos, 6.5) then
                                local pr = fruitInst:FindFirstChildWhichIsA("ProximityPrompt", true)
                                if pr then triggerPromptSafe(pr) end
                            end
                        end
                    end
                end

                -- Priority 2: Auto-Feed Incubator when carrying a non-protected Fruit tool
                if not acted and cfg.autoFeedIncubator then
                    local fruitTool = findFruitToolInInventory(cfg)
                    if fruitTool then
                        local eggPr = findPlotEggPrompt(myPlot)
                        local pPos = eggPr and getInstPos(eggPr.Parent)
                        if pPos then
                            acted = true
                            autoState.walkActivity = "Auto-Feeding Incubator"
                            if walkStepToward(char, hrp, hum, pPos, 6.5) then
                                if fruitTool.Parent ~= char then
                                    pcall(function() hum:EquipTool(fruitTool) end)
                                end
                                triggerPromptSafe(eggPr)
                            end
                        end
                    end
                end

                -- Priority 3: Auto-Hatch Ready Pen Eggs
                if not acted and cfg.autoHatchEggs then
                    local readyEgg = findReadyPenEgg(myPlot)
                    if readyEgg then
                        local ePos = getInstPos(readyEgg)
                        if ePos then
                            acted = true
                            autoState.walkActivity = "Auto-Hatching Eggs"
                            if walkStepToward(char, hrp, hum, ePos, 6.5) then
                                local pr = readyEgg:FindFirstChildWhichIsA("ProximityPrompt", true)
                                if pr then triggerPromptSafe(pr) end
                                local hatchRem = getEggRemote("HatchEgg")
                                if hatchRem and hatchRem:IsA("RemoteEvent") then
                                    pcall(function() hatchRem:FireServer(readyEgg) end)
                                end
                            end
                        end
                    end
                end

                -- Priority 4: Auto-Chop Standing Trees (follows same Fruit & Tree Priority!)
                if not acted and cfg.autoChop then
                    local rem = getEggRemote("TreeChop")
                    if rem and rem:IsA("RemoteEvent") then
                        local tree, dist, treeMeta = findStandingTree(hrp.Position, cfg)
                        if tree then
                            acted = true
                            if treeMeta and treeMeta.isMutated then
                                autoState.walkActivity = "Chopping Mutated Tree"
                            else
                                autoState.walkActivity = "Auto-Chopping Trees"
                            end
                            ensureAxeEquipped(char)
                            if dist <= 11 then
                                rem:FireServer(tree)
                                autoState.chopsCount = autoState.chopsCount + 1
                            else
                                local okP, piv = pcall(function() return tree:GetPivot() end)
                                if okP and piv then
                                    local tPos = piv.Position
                                    local dir = Vector3.new(hrp.Position.X - tPos.X, 0, hrp.Position.Z - tPos.Z)
                                    local unit = dir.Magnitude > 0.1 and dir.Unit or Vector3.new(1, 0, 0)
                                    local walkGoal = Vector3.new(tPos.X + unit.X * 5.5, tPos.Y, tPos.Z + unit.Z * 5.5)
                                    walkStepToward(char, hrp, hum, walkGoal, 3.0)
                                end
                            end
                        end
                    end
                end

                -- Priority 5: Auto-Train Force on Plot Training Pad
                if not acted and cfg.autoTrain then
                    local trModel, trPos = getPlotTrainingSpot(myPlot)
                    if trPos then
                        acted = true
                        autoState.walkActivity = "Auto-Training Force"
                        if walkStepToward(char, hrp, hum, trPos, 5.5) then
                            ensureAxeEquipped(char)
                            local treeChopRem = getEggRemote("TreeChop")
                            local trainHitRem = getEggRemote("TrainHit")
                            if trModel and treeChopRem and treeChopRem:IsA("RemoteEvent") then
                                pcall(function() treeChopRem:FireServer(trModel) end)
                            end
                            if trainHitRem and trainHitRem:IsA("RemoteEvent") then
                                pcall(function() trainHitRem:FireServer() end)
                            end
                        end
                    end
                end

                if not acted then
                    autoState.walkActivity = ""
                end
            end)
            task.wait(acted and 0.55 or 1.2)
        end
    end
end)

local function collectSnapshot(cfg)
    local stats = {}
    local prios = {}
    local sources = {}
    local items = {}
    local eggs = {}
    local pets = {}
    local mounts = {}
    local equippedMount = nil
    local meta = { incomePerSec = 0, hatched = 0 }
    local discoveredKeys = {}
    local playtimeSeconds = nil
    local playtimeSecondsSource = nil

    if not lp then
        lp = Players.LocalPlayer
    end
    if not lp then
        return stats, items, discoveredKeys, sources, eggs, pets, mounts, meta
    end

    -- 1. Authoritative Roblox ValueBase folders on LocalPlayer (prioritas 100..130)
    if cfg.trackTimePoints or cfg.trackCashAndForce then
        local statFolders = {
            { name = "leaderstats", basePrio = 110, allowShortP = true },
            { name = "Currencies", basePrio = 110, allowShortP = true },
            { name = "Currency", basePrio = 110, allowShortP = true },
            { name = "PlayerData", basePrio = 100, allowShortP = true },
            { name = "Data", basePrio = 100, allowShortP = true },
            { name = "Stats", basePrio = 100, allowShortP = false },
        }
        for _, spec in ipairs(statFolders) do
            local f = lp:FindFirstChild(spec.name)
            if f then
                for _, child in ipairs(f:GetDescendants()) do
                    if child:IsA("ValueBase") then
                        local ok, val = pcall(function() return child.Value end)
                        if ok and val ~= nil then
                            local sval = tostring(val)
                            if #sval <= 32 then
                                table.insert(discoveredKeys, spec.name .. "." .. child.Name .. "=" .. sval)
                            end
                            if isPlaytimeSecondsKey(child.Name) then
                                local sec = parseNum(val)
                                if sec and sec >= 0 and playtimeSeconds == nil then
                                    playtimeSeconds = sec
                                    playtimeSecondsSource = spec.name .. "." .. child.Name
                                end
                            else
                                local bucket, bonus = classifyKey(child.Name, spec.allowShortP)
                                if bucket then
                                    recordStat(stats, prios, sources, bucket, val, spec.basePrio + bonus, spec.name .. "." .. child.Name, cfg)
                                end
                            end
                        end
                    end
                end
            end
        end
    end

    if cfg.trackBackpackTools then
        local invFolders = { "Inventory", "Eggs", "Pets", "Fruits", "Axes" }
        for _, fname in ipairs(invFolders) do
            local f = lp:FindFirstChild(fname)
            if f then
                for _, child in ipairs(f:GetDescendants()) do
                    if child:IsA("ValueBase") then
                        local ok, val = pcall(function() return child.Value end)
                        if ok and val ~= nil then
                            local cnt = parseNum(val) or 1
                            if cnt > 0 then
                                items[child.Name] = (items[child.Name] or 0) + cnt
                            end
                        end
                    end
                end
            end
        end
    end

    -- 2. Attributes on LocalPlayer (prioritas 90..115) + PenEggs/PenPets/Mounts/Income
    local okAttr, attrs = pcall(function() return lp:GetAttributes() end)
    if okAttr and type(attrs) == "table" then
        for k, v in pairs(attrs) do
            local kStr = tostring(k)
            if type(v) == "number" or type(v) == "string" then
                local sval = type(v) == "number" and tostring(math.floor(v)) or tostring(v)
                if #sval <= 28 then
                    table.insert(discoveredKeys, "attr." .. kStr .. "=" .. sval)
                end

                if cfg.trackCashAndForce and kStr == "IncomePerSecond" then
                    local inc = parseNum(v)
                    if inc and inc > 0 then
                        meta.incomePerSec = inc
                    end
                elseif cfg.trackEggsAndPets and kStr == "Hatched" then
                    local h = parseNum(v)
                    if h and h > 0 then
                        meta.hatched = h
                    end
                elseif cfg.trackEggsAndPets and kStr == "PenEggs" then
                    eggs = decodeCollectionAttr(v, "Legendary")
                elseif cfg.trackEggsAndPets and kStr == "PenPets" then
                    pets = decodeCollectionAttr(v, "Epic")
                elseif cfg.trackEggsAndPets and kStr == "MountsOwned" then
                    mounts = decodeCollectionAttr(v, "Mythic")
                elseif cfg.trackEggsAndPets and kStr == "EquippedMount" and type(v) == "string" and #v > 0 then
                    equippedMount = v
                elseif isPlaytimeSecondsKey(kStr) then
                    local sec = parseNum(v)
                    if sec and sec >= 0 and playtimeSeconds == nil then
                        playtimeSeconds = sec
                        playtimeSecondsSource = "attr." .. kStr
                    end
                else
                    local bucket, bonus = classifyKey(kStr, true)
                    if bucket then
                        recordStat(stats, prios, sources, bucket, v, 90 + bonus, "attr." .. kStr, cfg)
                    end
                end
            end
        end
        if cfg.trackEggsAndPets and equippedMount and #equippedMount > 0 then
            local exists = false
            for _, m in ipairs(mounts) do
                if m.name == equippedMount then
                    exists = true
                    break
                end
            end
            if not exists then
                table.insert(mounts, { name = equippedMount, rarity = "Mythic", count = 1 })
            end
        end
    end

    -- 3. Backpack & Equipped Tools (Eggs, Fruits, Axes, Traps)
    if cfg.trackBackpackTools then
        local function scanTools(container)
            if not container then return end
            for _, child in ipairs(container:GetChildren()) do
                if child:IsA("Tool") then
                    local tname = tostring(child.Name or "")
                    if #tname > 0 then
                        items[tname] = (items[tname] or 0) + 1
                    end
                end
            end
        end
        scanTools(lp:FindFirstChild("Backpack"))
        scanTools(lp.Character)
    end

    -- 4. Visible PlayerGui HUD TextLabels (HANYA fallback prioritas 30..65, menolak Shop/Modal/Button/Timer!)
    if (cfg.trackTimePoints and stats.playtime_coins == nil) or (cfg.trackCashAndForce and stats.coins == nil) then
        local pg = lp:FindFirstChild("PlayerGui")
        if pg then
            for _, gui in ipairs(pg:GetChildren()) do
                if gui:IsA("ScreenGui") and gui.Enabled ~= false and not isInsideNonHudContainer(gui) then
                    for _, d in ipairs(gui:GetDescendants()) do
                        if d:IsA("TextLabel") and d.Visible then
                            local txt = tostring(d.Text or "")
                            if #txt > 0 and #txt <= 24 and string.match(txt, "%d") and not isTimeOrNoiseText(txt) then
                                if not isInsideNonHudContainer(d) then
                                    local nm = tostring(d.Name or "")
                                    local pnm = d.Parent and tostring(d.Parent.Name or "") or ""
                                    local inHud = isCurrencyHudContainer(d)
                                    local hudBonus = inHud and 15 or 0
                                    local b1, s1 = classifyKey(nm, false)
                                    local b2, s2 = classifyKey(pnm, false)
                                    local bucket = b1 or b2
                                    local specBonus = b1 and s1 or s2
                                    if bucket then
                                        recordStat(
                                            stats,
                                            prios,
                                            sources,
                                            bucket,
                                            txt,
                                            40 + hudBonus + math.floor(specBonus / 2),
                                            "gui." .. gui.Name .. "." .. pnm .. "." .. nm,
                                            cfg
                                        )
                                    elseif cfg.trackTimePoints and string.match(txt, "^%s*%d[%d,%.]*[KMB]?%s*[Pp]%s*$") then
                                        recordStat(
                                            stats,
                                            prios,
                                            sources,
                                            "playtime_coins",
                                            txt,
                                            30 + hudBonus,
                                            "gui." .. gui.Name .. "." .. pnm .. "." .. nm,
                                            cfg
                                        )
                                    end
                                end
                            end
                        end
                    end
                end
            end
        end
    end

    -- 5. Fallback terakhir (prio 20): jika game hanya expose attr.PlayTime (detik) dan belum ada saldo P tersendiri, konversi 1 P / 60 detik
    if cfg.trackTimePoints and stats.playtime_coins == nil and playtimeSeconds ~= nil then
        recordStat(
            stats,
            prios,
            sources,
            "playtime_coins",
            math.floor(playtimeSeconds / 60),
            20,
            tostring(playtimeSecondsSource or "PlayTime") .. "/60",
            cfg
        )
    end

    return stats, items, discoveredKeys, sources, eggs, pets, mounts, meta
end

local function emit(primary, secondary, activity, extra)
    local payload = {
        primary = tostring(primary or "-"),
        secondary = tostring(secondary or "-"),
        activity = tostring(activity or "AFK Live"),
        extra = extra or {},
    }
    local ok, encoded = pcall(function()
        return HttpService:JSONEncode(payload)
    end)
    if ok and encoded then
        print("[TRACKSTATS] " .. encoded)
    end
end

local bootLogged = false
local lastTpVal = nil
local lastTpChangedAt = nil

emit("Joined", "Loading stats...", "Chop a Tree AFK", {})
task.wait(4)

while running do
    local cfg = readSettings()
    local ok, stats, items, keys, sources, eggs, pets, mounts, meta = pcall(collectSnapshot, cfg)
    if ok then
        local pCoins = cfg.trackTimePoints and math.floor(tonumber(stats.playtime_coins) or 0) or 0
        local coins = cfg.trackCashAndForce and math.floor(tonumber(stats.coins) or 0) or 0
        local choco = cfg.trackCashAndForce and math.floor(tonumber(stats.chocolate) or 0) or 0
        local strVal = cfg.trackCashAndForce and math.floor(tonumber(stats.strength) or 0) or 0
        local zoneVal = cfg.trackCashAndForce and math.floor(tonumber(stats.zone) or 0) or 0
        local incSec = cfg.trackCashAndForce and math.floor(tonumber(meta and meta.incomePerSec) or 0) or 0
        local hatchedVal = cfg.trackEggsAndPets and math.floor(tonumber(meta and meta.hatched) or 0) or 0

        if cfg.trackTimePoints then
            local nowClock = os.clock()
            if lastTpVal == nil or pCoins ~= lastTpVal then
                lastTpVal = pCoins
                lastTpChangedAt = nowClock
            end
        else
            lastTpVal = nil
            lastTpChangedAt = nil
        end

        if hasAnyAutoEnabled(cfg) then
            pcall(runMaintenanceSweep, cfg, pCoins, coins)
        end

        if not bootLogged then
            bootLogged = true
            local srcInfo = string.format(
                "pCoins=%d (%s) | coins=%d (%s) | str=%d (%s) | interval=%ds | primary=%s | auto=%s",
                pCoins,
                tostring(sources.playtime_coins or "none"),
                coins,
                tostring(sources.coins or "none"),
                strVal,
                tostring(sources.strength or "none"),
                cfg.reportIntervalSec,
                cfg.primaryMetric,
                hasAnyAutoEnabled(cfg) and "ON" or "OFF"
            )
            print("[LOG] Chop a Tree TrackStats: " .. srcInfo)
            -- Cetak semua key dalam potongan <= 220 char agar tidak terpotong batas log
            local chunk = {}
            local chunkLen = 0
            for _, kv in ipairs(keys) do
                if chunkLen + #kv + 3 > 220 and #chunk > 0 then
                    print("[LOG] Chop a Tree keys: " .. table.concat(chunk, " | "))
                    chunk = {}
                    chunkLen = 0
                end
                table.insert(chunk, kv)
                chunkLen = chunkLen + #kv + 3
            end
            if #chunk > 0 then
                print("[LOG] Chop a Tree keys: " .. table.concat(chunk, " | "))
            end
        end

        local primary
        local secParts = {}
        if cfg.primaryMetric == "Playtime Coins (P)" and cfg.trackTimePoints then
            primary = "Playtime: " .. tostring(pCoins) .. " P"
            if cfg.trackCashAndForce and coins > 0 then
                table.insert(secParts, "Coins: " .. fmtCompact(coins))
            end
        else
            primary = (cfg.trackCashAndForce and coins > 0 and ("Coins: " .. fmtCompact(coins)))
                or (cfg.trackTimePoints and pCoins > 0 and ("Playtime: " .. tostring(pCoins) .. " P"))
                or ("Online (" .. tostring(#Players:GetPlayers()) .. "p)")
        end

        if choco > 0 then table.insert(secParts, "Choco: " .. fmtCompact(choco)) end
        if strVal > 0 then table.insert(secParts, "STR: " .. fmtCompact(strVal)) end
        if incSec > 0 then table.insert(secParts, fmtCompact(incSec) .. "/s") end
        if zoneVal > 0 then table.insert(secParts, "Zone " .. tostring(zoneVal)) end
        if cfg.trackTimePoints and pCoins > 0 and cfg.primaryMetric ~= "Playtime Coins (P)" then
            table.insert(secParts, "Playtime: " .. tostring(pCoins) .. " P")
        end
        local secondary = #secParts > 0 and table.concat(secParts, " · ") or (tostring(#Players:GetPlayers()) .. " in server")

        local activity = "Chop a Tree AFK"
        if autoState.tutRunning and #autoState.tutStatus > 0 then
            activity = autoState.tutStatus
        elseif cfg.trackTimePoints and cfg.targetTimePoints > 0 and pCoins >= cfg.targetTimePoints then
            activity = "Target " .. tostring(cfg.targetTimePoints) .. " P Reached!"
        elseif cfg.trackTimePoints and cfg.stallAlert and lastTpChangedAt ~= nil
            and (os.clock() - lastTpChangedAt) >= (cfg.stallAlertMin * 60) then
            activity = "TimePoints Stalled!"
        elseif #autoState.walkActivity > 0 then
            activity = autoState.walkActivity
        elseif cfg.autoChop then
            activity = "Auto-Chopping Trees"
        elseif cfg.autoTrain then
            activity = "Auto-Training Force"
        elseif hasAnyAutoEnabled(cfg) then
            activity = "Auto-Claims + AFK"
        end

        local extra = {
            playtime_coins = pCoins,
        }
        if cfg.trackCashAndForce then
            extra.coins = coins
            extra.chocolate = choco
            extra.strength = strVal
            extra.zone = zoneVal
            if incSec > 0 then
                extra.income_per_sec = incSec
            end
        end
        if cfg.trackEggsAndPets then
            if eggs and #eggs > 0 then extra.eggs = eggs end
            if pets and #pets > 0 then extra.pets = pets end
            if mounts and #mounts > 0 then extra.mounts = mounts end
            if hatchedVal > 0 then extra.hatched = hatchedVal end
        end
        if cfg.trackBackpackTools then
            extra.items = items
        end

        emit(primary, secondary, activity, extra)
    end
    autoState.settingsDirty = false
    local waitSec = cfg.reportIntervalSec or 10
    for _ = 1, waitSec do
        if not running or autoState.settingsDirty then break end
        task.wait(1)
    end
end
