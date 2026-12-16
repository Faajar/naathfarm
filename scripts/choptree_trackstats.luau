-- Chop a Tree and Grow an Egg — Live TrackStats (Read-Only Telemetry)
-- Membaca Playtime Coins (P), Cash/Coins, Strength, Chocolate, Zone, dan Backpack/HUD untuk dashboard NaathFarm Results.

if type(_G.__NAATH_TEARDOWN) == "function" then
    pcall(_G.__NAATH_TEARDOWN)
end

local running = true
_G.__NAATH_TEARDOWN = function()
    running = false
end

local Players = game:GetService("Players")
local HttpService = game:GetService("HttpService")
local lp = Players.LocalPlayer

local function parseNum(val)
    if type(val) == "number" then
        return val
    end
    local s = tostring(val or ""):gsub(",", ""):gsub("%$", ""):gsub("%s+", "")
    local numStr, suf = string.match(s, "(-?%d+%.?%d*)([kKmMbBtTqQ]?)")
    local n = tonumber(numStr)
    if not n then
        return nil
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

local function classifyKey(rawKey)
    local k = string.lower(tostring(rawKey or ""))
    if k == "p" or string.find(k, "playtime", 1, true) or string.find(k, "pcoin", 1, true)
        or string.find(k, "p_coin", 1, true) or string.find(k, "point", 1, true) then
        return "playtime_coins"
    end
    if string.find(k, "choco", 1, true) or string.find(k, "cocoa", 1, true) then
        return "chocolate"
    end
    if string.find(k, "strength", 1, true) or string.find(k, "power", 1, true) or k == "str" then
        return "strength"
    end
    if string.find(k, "cash", 1, true) or string.find(k, "coin", 1, true)
        or string.find(k, "money", 1, true) or string.find(k, "gold", 1, true) then
        return "coins"
    end
    if string.find(k, "zone", 1, true) or string.find(k, "area", 1, true) or string.find(k, "stage", 1, true) then
        return "zone"
    end
    if string.find(k, "rebirth", 1, true) then
        return "rebirths"
    end
    return nil
end

local function recordStat(stats, key, rawVal)
    local bucket = classifyKey(key)
    if not bucket then
        return
    end
    local n = parseNum(rawVal)
    if n and n >= 0 then
        if stats[bucket] == nil or n > stats[bucket] then
            stats[bucket] = n
        end
    end
end

local function collectSnapshot()
    local stats = {}
    local items = {}
    local discoveredKeys = {}

    if not lp then
        lp = Players.LocalPlayer
    end
    if not lp then
        return stats, items, discoveredKeys
    end

    -- 1. Standard Roblox ValueBase folders on LocalPlayer (read-only)
    local folderNames = { "leaderstats", "Data", "Stats", "PlayerData", "Currencies", "Currency", "Inventory", "Eggs", "Pets", "Fruits", "Axes" }
    for _, fname in ipairs(folderNames) do
        local f = lp:FindFirstChild(fname)
        if f then
            for _, child in ipairs(f:GetDescendants()) do
                if child:IsA("ValueBase") then
                    local ok, val = pcall(function() return child.Value end)
                    if ok and val ~= nil then
                        table.insert(discoveredKeys, fname .. "." .. child.Name .. "=" .. tostring(val))
                        recordStat(stats, child.Name, val)
                        if fname == "Inventory" or fname == "Eggs" or fname == "Pets" or fname == "Fruits" or fname == "Axes" then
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

    -- 2. Attributes on LocalPlayer (read-only)
    local okAttr, attrs = pcall(function() return lp:GetAttributes() end)
    if okAttr and type(attrs) == "table" then
        for k, v in pairs(attrs) do
            if type(v) == "number" or type(v) == "string" then
                table.insert(discoveredKeys, "attr." .. tostring(k) .. "=" .. tostring(v))
                recordStat(stats, k, v)
            end
        end
    end

    -- 3. Backpack & Equipped Tools (Eggs, Fruits, Axes, Pets)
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

    -- 4. Visible PlayerGui HUD TextLabels (fallback when values live only in HUD)
    local pg = lp:FindFirstChild("PlayerGui")
    if pg then
        for _, gui in ipairs(pg:GetChildren()) do
            if gui:IsA("ScreenGui") and gui.Enabled ~= false then
                for _, d in ipairs(gui:GetDescendants()) do
                    if d:IsA("TextLabel") and d.Visible then
                        local txt = tostring(d.Text or "")
                        if #txt > 0 and #txt <= 32 and string.match(txt, "%d") then
                            local nm = tostring(d.Name or "")
                            local pnm = d.Parent and tostring(d.Parent.Name or "") or ""
                            local bucket = classifyKey(nm) or classifyKey(pnm)
                            if bucket then
                                recordStat(stats, bucket, txt)
                            elseif string.match(txt, "^%s*%d[%d,%.]*[kKmMbB]?%s*[Pp]%s*$") then
                                recordStat(stats, "playtime_coins", txt)
                            end
                        end
                    end
                end
            end
        end
    end

    return stats, items, discoveredKeys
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
emit("Joined", "Loading stats...", "Chop a Tree AFK", {})
task.wait(4)

while running do
    local ok, stats, items, keys = pcall(collectSnapshot)
    if ok then
        if not bootLogged then
            bootLogged = true
            local preview = {}
            for i = 1, math.min(12, #keys) do
                table.insert(preview, keys[i])
            end
            if #preview > 0 then
                print("[LOG] Chop a Tree TrackStats detected: " .. table.concat(preview, " | "))
            else
                print("[LOG] Chop a Tree TrackStats active (monitoring HUD & Backpack)")
            end
        end

        local pCoins = stats.playtime_coins or 0
        local coins = stats.coins or 0
        local choco = stats.chocolate or 0
        local strVal = stats.strength or 0
        local zoneVal = stats.zone or 0

        local primary = coins > 0 and ("Coins: " .. fmtCompact(coins))
            or (pCoins > 0 and ("Playtime: " .. tostring(pCoins) .. " P"))
            or ("Online (" .. tostring(#Players:GetPlayers()) .. "p)")

        local secParts = {}
        if choco > 0 then table.insert(secParts, "Choco: " .. fmtCompact(choco)) end
        if strVal > 0 then table.insert(secParts, "STR: " .. fmtCompact(strVal)) end
        if zoneVal > 0 then table.insert(secParts, "Zone " .. tostring(zoneVal)) end
        if #secParts == 0 and pCoins > 0 then
            table.insert(secParts, "Playtime: " .. tostring(pCoins) .. " P")
        end
        local secondary = #secParts > 0 and table.concat(secParts, " · ") or (tostring(#Players:GetPlayers()) .. " in server")

        local extra = {
            playtime_coins = pCoins,
            coins = coins,
            chocolate = choco,
            strength = strVal,
            zone = zoneVal,
            items = items,
        }
        emit(primary, secondary, "Chop a Tree AFK", extra)
    end
    for _ = 1, 10 do
        if not running then break end
        task.wait(1)
    end
end
